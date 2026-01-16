import argparse
import os
import sys
import time
import tarfile
import bz2

from compression import zstd
from pathlib import Path
from threading import Thread, Event

class ProgressBar:

    def __init__(self, description):
        self.total = 100
        self.description = description
        self.progress = 0
        self.event = Event()
        self.thread = Thread(target=self._animate)
        self.thread.daemon = True
        self._last_percent = -1

    def _animate(self):
        while not self.event.is_set() and self.progress <= self.total:
            percent = self.progress / self.total * 100
            if int(percent) != self._last_percent:
                bar_length = 40
                filled_length = int(bar_length * self.progress // self.total)
                bar = '/' * filled_length + ' ' * (bar_length - filled_length)
                sys.stdout.write(f'\r{self.description}: |{bar}| {percent:.1f}% ')
                sys.stdout.flush()
                self._last_percent = int(percent)
            time.sleep(0.05)

    def update(self, value):
        self.progress = min(value, self.total)
    
    def start(self):
        self.event.clear()
        self.thread.start()

    def stop(self):
        self.event.set()
        self.thread.join()
        bar_length = 40
        bar = '/' * bar_length
        sys.stdout.write(f'\r{self.description}: |{bar}| 100.0% \n')
        sys.stdout.flush()

class Archiver:

    def __init__(self, benchmark=False, progress=False):
        self.benchmark = benchmark
        self.progress = progress
        self.progress_bar = None

    def _detectCompressionMethod(self, filename):
        filename = str(filename).lower()

        mapping = {
            '.zst': 'zstd',
            '.zstd': 'zstd',
            '.bz': 'bz2',
            '.bz2': 'bz2',
            '.tar': 'tar',
            '.tar.zst': 'tar_zstd', 
            '.tar.zstd': 'tar_zstd',
            '.tar.bz': 'tar_bz2',
            '.tar.bz2': 'tar_bz2'
        }

        for ext in sorted(mapping.keys(), key=len, reverse=True):
            if filename.endswith(ext):
                return mapping[ext]
        return None
        
    def _isArchiveFile(self, filename):
        archive_extensions = {'.zst', '.zstd', '.bz', '.bz2', '.tar', 
                             '.tar.zst', '.tar.zstd', '.tar.bz', '.tar.bz2'}
        return any(str(filename).lower().endswith(ext) for ext in archive_extensions)
    
    def _checkUseTar(self, source):
        if isinstance(source, list):
            return any(Path(s).is_dir() for s in source) or len(source) > 1
        return Path(source).is_dir()

    def _countFiles(self, sources):
        total = 0
        if isinstance(sources, list):
            for s in sources:
                p = Path(s)
                if p.is_dir():
                    for _, _, files in os.walk(s):
                        total += len(files)
                else:
                    total += 1
        else:
            p = Path(sources)
            if p.is_dir():
                for _, _, files in os.walk(sources):
                    total += len(files)
            else:
                total = 1
        return total

    def _createTarArchive(self, sources, tar_path, cb=None):
        total = self._countFiles(sources)
        done = 0
        
        with tarfile.open(tar_path, 'w') as tar:
            files = []
            if isinstance(sources, list):
                for s in sources:
                    p = Path(s)
                    if p.is_dir():
                        for root, _, fl in os.walk(s):
                            for f in fl:
                                files.append(Path(root) / f)
                    else:
                        files.append(p)
            else:
                p = Path(sources)
                if p.is_dir():
                    for root, _, fl in os.walk(sources):
                        for f in fl:
                            files.append(Path(root) / f)
                else:
                    files.append(p)
            for f in files:
                arcname = str(f.relative_to(Path.cwd())) if f.is_absolute() else str(f)
                tar.add(f, arcname=arcname)
                done += 1
                if cb:
                    cb(done / total * 100)

    def _extractTarArchive(self, tar_path, extract_path, cb=None):
        with tarfile.open(tar_path, 'r') as tar:
            members = tar.getmembers()
            total = len(members)
            for i, m in enumerate(members):
                tar.extract(m, path=extract_path, filter='data')
                if cb:
                    cb((i + 1) / total * 100)

    def _compressFile(self, input_path, output_path, method, cb=None):
        p_in = Path(input_path)
        total_size = p_in.stat().st_size
        processed = 0

        if method == 'zstd':
            chunks = []
            with open(p_in, 'rb') as fi:
                chunk_size = 8192
                while chunk := fi.read(chunk_size):
                    chunks.append(chunk)
                    processed += len(chunk)
                    if cb and total_size > 0:
                        progress = min(99, processed / total_size * 100)
                        cb(progress)
            
            data = b''.join(chunks)
            compressed = zstd.compress(data, level=3)
            
            with open(output_path, 'wb') as fo:
                fo.write(compressed)
                
            if cb:
                cb(100)
                
        elif method == 'bz2':
            processed = 0
            with open(p_in, 'rb') as fi, bz2.open(output_path, 'wb') as fo:
                while chunk := fi.read(8192):
                    processed += len(chunk)
                    fo.write(chunk)
                    if cb and total_size > 0:
                        progress = min(99, processed / total_size * 100)
                        cb(progress)
            if cb:
                cb(100)

    def _decompressFile(self, input_path, output_path, method, cb=None):
        p_in = Path(input_path)
        input_size = p_in.stat().st_size
        
        if method == 'zstd':
            with open(p_in, 'rb') as fi:
                compressed_data = fi.read()
            
            decompressed = zstd.decompress(compressed_data)
            decompressed_size = len(decompressed)
            
            chunk_size = 8192
            with open(output_path, 'wb') as fo:
                for i in range(0, decompressed_size, chunk_size):
                    chunk = decompressed[i:i + chunk_size]
                    fo.write(chunk)
                    if cb and decompressed_size > 0:
                        progress = (i + len(chunk)) / decompressed_size * 100
                        cb(min(99, progress))
            
            if cb:
                cb(100)
                                
        elif method == 'bz2':
            processed = 0
            with bz2.open(p_in, 'rb') as fi, open(output_path, 'wb') as fo:
                while chunk := fi.read(8192):
                    processed += len(chunk)
                    fo.write(chunk)
                    if cb and input_size > 0:
                        progress = min(99, processed / (input_size * 3) * 100)
                        cb(progress)
            
            if cb:
                cb(100)

    def _addExtension(self, filename, method):
        path = Path(filename)
        
        extension_map = {
            'zstd': '.zst',
            'bz2': '.bz2', 
            'tar': '.tar',
            'tar_zstd': '.tar.zst',
            'tar_bz2': '.tar.bz2'
        }
        
        if method not in extension_map:
            return filename
        
        expected_extension = extension_map[method]
        current_ext = ''.join(path.suffixes).lower()
        
        if current_ext == expected_extension:
            return filename
        
        return str(path) + expected_extension
                                         
    def compress(self, sources, output_path, method):
        start = time.time()
        use_tar = self._checkUseTar(sources)
        
        output_path = self._addExtension(output_path, method)

        if self.progress:
            self.progress_bar = ProgressBar("Сжатие")
            self.progress_bar.start()

        try:
            if method.startswith('tar_'):
                temp_tar = Path(str(output_path) + ".temp.tar")
                self._createTarArchive(sources, temp_tar,
                                     self.progress_bar.update if self.progress else None)
                
                algo = method[4:]
                self._compressFile(temp_tar, output_path, algo,
                                 self.progress_bar.update if self.progress else None)
                temp_tar.unlink()
                
            elif use_tar:
                if method in ['bz2', 'zstd']:
                    temp_tar = Path(str(output_path) + ".temp.tar")
                    self._createTarArchive(sources, temp_tar,
                                         self.progress_bar.update if self.progress else None)
                    self._compressFile(temp_tar, output_path, method,
                                     self.progress_bar.update if self.progress else None)
                    temp_tar.unlink()
                elif method == 'tar':
                    self._createTarArchive(sources, output_path,
                                         self.progress_bar.update if self.progress else None)
            else:
                if isinstance(sources, list):
                    sources = sources[0]
                self._compressFile(sources, output_path, method,
                                 self.progress_bar.update if self.progress else None)

            if self.progress:
                self.progress_bar.stop()
                
            print(f"[Успех] Файл хранится: {output_path}")
            if self.benchmark:
                print(f"Время выполнения: {time.time() - start:.2f} сек")
                
        except Exception as e:
            if self.progress:
                self.progress_bar.stop()
            raise e

    def decompress(self, input_path, output_path=None, method=None):
        start = time.time()
        p_in = Path(input_path)

        if output_path is None:
            output_path = p_in.with_suffix('')
                        
        if output_path.exists():
            base_name = output_path.stem
            extension = output_path.suffix
            counter = 1
            new_output = Path(f"{base_name}_{counter}{extension}")
            while new_output.exists():
                counter += 1
                new_output = Path(f"{base_name}_{counter}{extension}")
            output_path = new_output
                            
        if self.progress:
            self.progress_bar = ProgressBar("Распаковка")
            self.progress_bar.start()

        try:
            if method.startswith('tar_') or method == 'tar':
                if method.startswith('tar_'):
                    algo = method[4:]
                    temp_tar = Path(str(p_in) + ".temp.tar")
                    self._decompressFile(p_in, temp_tar, algo,
                                       self.progress_bar.update if self.progress else None)
                    self._extractTarArchive(temp_tar, output_path,
                                          self.progress_bar.update if self.progress else None)
                    temp_tar.unlink()
                else:
                    self._extractTarArchive(p_in, output_path,
                                          self.progress_bar.update if self.progress else None)
            else:
                self._decompressFile(p_in, output_path, method,
                                   self.progress_bar.update if self.progress else None)

            if self.progress:
                self.progress_bar.stop()
                
            print(f"[Успех] Распаковано в: {output_path}")
            if self.benchmark:
                print(f"Время выполнения: {time.time() - start:.2f} сек")
                
        except Exception as e:
            if self.progress:
                self.progress_bar.stop()
            raise e

def main():
    parser = argparse.ArgumentParser(description="Архиватор/распаковщик (bz2, zstd)")
    parser.add_argument("sources", nargs="+", help="Исходные файлы для сжатия или архив для распаковки")
    parser.add_argument("target", nargs="?", help="Целевой файл для сжатия")
    parser.add_argument("-b", "--benchmark", action="store_true", help="Показать время выполнения")
    parser.add_argument("-p", "--progress", action="store_true", help="Показать прогресс-бар")
    args = parser.parse_args()

    arch = Archiver(args.benchmark, args.progress)

    try:
        if len(args.sources) >= 2 and not arch._isArchiveFile(args.sources[-1]):
            target_file = args.sources[-1]
            source_files = args.sources[:-1]
            
            for source in source_files:
                if not Path(source).exists():
                    raise ValueError(f"[Ошибка] Файл или папка не существует: {source}")
            
            method = arch._detectCompressionMethod(target_file)
            if not method:
                print(f"[Предупреждение] Не удалось определить метод сжатия для '{target_file}', используется zstd.")
                method = 'zstd'
            
            print(f"Режим: Сжатие")
            print(f"Источник(-и): {source_files}")
            print(f"Цель: {target_file}")
            print(f"Метод: {method}")
            
            arch.compress(source_files, target_file, method)
            
        elif len(args.sources) == 1 and arch._isArchiveFile(args.sources[0]):
            src = args.sources[0]
            
            if not Path(src).exists():
                raise ValueError(f"[Ошибка] Архив не существует: {src}")
            
            method = arch._detectCompressionMethod(src)
            if not method:
                raise ValueError(f"[Ошибка] Неизвестный формат архива: {src}")
            
            print(f"Режим: Распаковка")
            print(f"Архив: {src}")
            print(f"Метод: {method}")
            
            arch.decompress(src, None, method)
            
        elif len(args.sources) >= 2 and arch._isArchiveFile(args.sources[-1]):
            target_file = args.sources[-1]
            source_files = args.sources[:-1]
            
            for source in source_files:
                if not Path(source).exists():
                    raise ValueError(f"[Ошибка] Файл или папка не существует: {source}")
            
            method = arch._detectCompressionMethod(target_file)
            if not method:
                print(f"[Предупреждение] Не удалось определить метод сжатия для '{target_file}', используется zstd.")
                method = 'zstd'
            
            print(f"Режим: Сжатие")
            print(f"Источник(-и): {source_files}")
            print(f"Цель: {target_file}")
            print(f"Метод: {method}")
            
            arch.compress(source_files, target_file, method)
            
        else:
            raise ValueError("Неверные аргументы. Использование:\n"
                           "\nСжатие файла: python arcive.py file.txt archive.ext\n"
                           "[Примечание] Для сохранения расширения файла используйте следующище формы записи:\n"
                           "[python arcive.py file.txt file.txt.ext]\n[python arcive.py file.txt file.tar.ext]\n"                           
                           "\nСжатие папки: python arcive.py folder archive.tar.zst\n"
                           "\nСжатие нескольких файлов: python arcive.py file1.txt file2.txt archive.tar\n"
                           "\nРаспаковка: python arcive.py archive.ext\n"
                           "\n[ext] - любой поддерживаемый формат архива: bz, bz2, zst, zstd, tar\n"
                           "\nЕсли не указать расширение, оно будет добавлено автоматически.")

    except Exception as e:
        print(f"\n[Ошибка] {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
