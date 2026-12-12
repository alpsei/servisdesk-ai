# Regresyon ve yeniden test ham çıktıları (12.12.2026)

- `same_files.txt`: v1.0 (`9dcafd1`) ile v1.1 (`27ab3ea`) arasında içeriği değişmemiş 32 test dosyası.
- `v1.0_pytest.txt`, `v1.1_pytest.txt` (+ `_junit.xml`): bu 32 dosyadaki 297 testin iki sürümdeki koşusu.
- `v1.0_retest.txt`, `v1.1_retest.txt` (+ `_retest_junit.xml`): düzeltmeler için yazılan 26 testin (DEF-01…04, CR-01) iki sürüme uygulanması. Sistem testleri v1.1'deki `tests/system/test_service_flow_web.py` dosyasından `test_retest_v11_web.py` adıyla kopyalanarak koşuldu.
- Yollar maskelendi: `<v1.0>`, `<v1.1>` sürüm klasörleri, `<venv>` Python sanal ortamı.
- Komut (`03_Application` içinden, `PYTHONPATH=src`, `LLM_PROVIDER=fake`, `NO_PROXY=127.0.0.1,localhost`): `python -m pytest -p no:cacheprovider -v -rA --junitxml=<dosya> <test dosyaları>`
