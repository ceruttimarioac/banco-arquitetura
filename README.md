## Rodar no PowerShell

```powershell
docker compose up -d --wait
& "C:\Python314\python.exe" -m pip install -r requirements.txt
& "C:\Python314\python.exe" -u app.py
```

## Rodar os testes

```powershell
python -m unittest -v testes_seguranca
python -W error -m compileall -q app.py banco.py conta_service.py seguranca.py
```
