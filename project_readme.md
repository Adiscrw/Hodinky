Toto je náš repozitář, ve kterém pracujeme na našem projektu.
Jeho základem je repozitář https://github.com/peterhinch/micropython-micro-gui,
který poskytuje technický softwarový základ pro ovládání displejů pomoci microcontrolerů, vetně základních grafických objektů.
Náš repozitář jsme rozšířili o ovladač `max30102`, a `bmi160`, ktere nam po importu do `main` umožňují komunikaci a násedné zpracování dat ze senzorů.
Samotn8 konfigurace používaného hardwaru probíhá v dalším skriptu, o který jsme rozšířili náš repozitář, `hardware_setup`, kde se definují piny používané displejem, tlačítky a i2c sběrnicí.

Samotný program pak běží ve skriptu `main`.

