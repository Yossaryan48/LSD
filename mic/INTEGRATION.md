# Offline integration
Windows reference: Python 3.13.17, SQLite 3.50.4. From repository root in CMD, create a fresh environment only if absent:

    py -3.13 -m venv .venv
    .venv\Scripts\python.exe -m pip install --only-binary=:all: psutil==7.2.2 pyarrow==26.0.1
    .venv\Scripts\python.exe -m pip check
    .venv\Scripts\python.exe -m unittest discover -s tests -v

Pipeline requires PyArrow. Rscript on PATH with arrow is optional. Temporary databases only. Synthetic build binding and validator; Python children replace LSD. Tests cover dispatch, contention, resource floors, forced timeout recovery, lease loss and 4100 observation joins. Actual timeout and process failure are separate supervisor tests. No claims about live LSD, prolonged heartbeat or OS crash recovery.
