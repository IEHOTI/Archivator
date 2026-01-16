# Archiver Utility

Утилита для сжатия и распаковки файлов с поддержкой различных форматов архивов.
<br>Выполнил Волков Никита, группа 932220

## Поддерживаемые форматы

- **bz2** - стандартное сжатие BZip2
- **zstd** - современное сжатие Zstd
- **tar** - TAR-архив без сжатия
- **tar.bz2** / **tar.bz** - TAR-архив со сжатием BZip2
- **tar.zstd** / **tar.zst** - TAR-архив со сжатием Zstd

## Установка

Убедитесь, что у вас установлен Python 3.14.0 и необходимые зависимости

## Использование

python arcive.py [options] [sources ...] [target]

options:
-  -h, --help            Показать сообщение-подсказку
-  -b, --benchmark       Показать время выполнения
-  -p, --progress        Показать прогресс-бар выполнения
  
positional arguments:
-  sources               Исходные файлы для сжатия или архив для распаковки
-  target                Целевой файл для сжатия
  
## Сжатие 

- Сжатие одного файла в формат zstd
python arcive.py document.txt archive.zst

- Сжатие с прогресс-баром и бенчмарком
python arcive.py -p -b image.jpg compressed.bz2

- Сжатие с автоматическим определением формата
python arcive.py data.csv archive.tar.zst

- Сжатие папки в tar архив
python arcive.py my_folder backup.tar

- Сжатие папки в сжатый архив
python arcive.py project/ project.tar.bz2

- Сжатие нескольких файлов
python arcive.py file1.txt file2.txt file3.txt archive.tar

- Сжатие файлов и папок вместе
python arcive.py document.txt images/ config.json backup.tar.zst

## Распаковка

- Распаковка архива (автоопределение формата)
python arcive.py archive.zst

- Распаковка с прогресс-баром
python arcive.py -p backup.tar.bz2

- Распаковка tar архива
python arcive.py data.tar

## Примечание

Zstd обеспечивает лучшее соотношение скорости и степени сжатия

При распаковке можно указать только имя архива - выходная папка определится автоматически

Для сохранения расширения файла используйте следующище формы записи ([ext] - любой поддерживаемый формат архива):
- [python arcive.py file.txt file.txt.ext]
- [python arcive.py file.txt file.tar.ext]

