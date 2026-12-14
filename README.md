# dupehunter

![tests](https://github.com/T-Max021/dupehunter/actions/workflows/tests.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

**Find duplicate files by their content and free up disk space. Fast, safe, zero dependencies.**

```text
$ dupehunter ~/Pictures ~/Downloads --min-size 100KB

[1] 3 copies x 48.2 MB
   keep  /home/me/Pictures/trip.mp4
   dup   /home/me/Downloads/trip.mp4
   dup   /home/me/Downloads/trip (1).mp4

[2] 2 copies x 3.1 MB
   keep  /home/me/Pictures/cat.jpg
   dup   /home/me/Downloads/IMG_2041.jpg

2 group(s) of duplicates. 99.5 MB can be freed.
```

## Why it's fast
Most files are ruled out without being read:
1. **Group by size.** Files with a unique size can't have a twin.
2. **Hash the first 64 KB.** This rules out most of the remaining look-alikes.
3. **Full hash (BLAKE2)** only for the files still left.

Names don't matter: `IMG_2041.jpg` and `cat.jpg` are matched if their bytes are identical.

## Safe by design
- Only **reports** by default. Nothing is touched.
- `--delete` keeps one copy and **moves** the others into `_dupehunter_trash/`, with a `restore-log.json` that records where each file came from. You delete the folder yourself when you're sure.
- Hard links and overlapping folders aren't counted as duplicates.
- Hidden files and folders are skipped unless you pass `--include-hidden`.

## Install
```bash
pip install git+https://github.com/T-Max021/dupehunter
```
Or download `dupehunter.py` and run it with Python.

## Usage
```bash
dupehunter PATH [PATH ...]           # report
dupehunter PATH --min-size 1MB       # skip small files
dupehunter PATH --json report.json   # save a report
dupehunter PATH --delete             # keep one, move the rest to the trash folder (asks first)
```

## Run the tests
```bash
python -m unittest -v
```

## License
MIT
