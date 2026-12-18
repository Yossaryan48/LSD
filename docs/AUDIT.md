# Audyt K+S-labor
W terminalu RStudio w katalogu projektu (Python 3.9+, bez pakietów):

```powershell
python -m unittest discover -s tests
python -m mic audit
```

W runtime/audit nadpisywane są inventory.csv (bajty i SHA-256), equations.csv, dependencies.csv i summary.json. Numery linii od 1. Sprawdź Cd → G w fun_KS_country.h. To indeks tekstowy .h/.cpp, nie parser C++: V/VL/VS/VLS z literalną nazwą przypisuje do ostatniej deklaracji w pliku. Nie rozstrzyga zakresów, preprocesora, zapisów, złożonych argumentów ani wywołań pośrednich. Nie uruchamia LSD.
