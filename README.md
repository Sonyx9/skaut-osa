# Skauting v Liberci – časová osa

Časová osa skautingu v Liberci a okolí od roku 1911 do dneška – web „Ve jménu lilie“. Statický web bez frameworku: Python skript sestaví stránky z tabulky v Markdownu.

## Data

- `data/casova-osa.md` – kopie poznámky „Časová osa – události“ ze Second Brain (`01_PROJEKTY/Skauting v Liberci – historie/`). **Zdrojem pravdy je poznámka v trezoru**; sem se kopíruje před každým pushem.
- Jeden řádek tabulky = jedna událost: `datum | přesnost | linka | událost | zdroj | ověření | DP`. Pravidla zápisu jsou v hlavičce souboru.

## Sestavení

```bash
python3 build.py                 # staging do dist/ (noindex + robots.txt Disallow)
PRODUCTION=1 python3 build.py    # produkce bez noindex
```

Build vygeneruje celý web do `dist/`: úvod (`index.html`), časovou osu (`osa.html`), rozcestník a stránky epoch (`epochy.html`, `epocha-*.html`), příběhy, osobnosti s vlastní stránkou pro každou osobu (`osobnost-*.html`), mapu, zdroje, formulář Doplnit a Kontakt. Vzhled je podle návrhu z 12/2026 (Design canvas „Ve jménu lilie – návrh webu“).

Zdrojáky jsou v `src/`: `styles.css` (celý vzhled včetně mobilu), `app.js` (filtry, rozbalování záznamů, kopírování odkazů, formuláře), `map.js` (Leaflet). Epochy, kapitoly (`periods`), milníky, obrázky, příběhy a fotky osobností se nastavují v `src/featured.json` – klíčem je datum řádku z tabulky. Všechny záznamy jsou ve statickém HTML, JavaScript jen filtruje.

Formuláře (Doplnit, Kontakt) posílají na `FORM_ACTION` v `build.py` – zatím zástupná adresa Google Apps Scriptu; dokud tam je `[APPS_SCRIPT_ID]`, formulář místo odeslání nabídne předvyplněný e-mail.

## Nasazení

Push do `main` spustí GitHub Actions (`.github/workflows/pages.yml`), který na sonyx9.github.io/skaut-osa nasadí jen stránku o přestěhování (`presun/`) s tlačítkem na odpovídající stránku memoriaeloci.cz (nasazuje ji `pages.yml` i `static.yml` – stačí jeden z nich). Lokální náhled: `python3 build.py` (staging s noindex) do `dist/`.

**Ostrý web je na memoriaeloci.cz/ve-jmenu-lilie/.** Sestavuje ho workflow repa `memoriae-loci`: stáhne toto repo a spustí

```bash
SITE_URL=https://memoriaeloci.cz/ve-jmenu-lilie/ CLEAN_URLS=1 HEAD_SNIPPET=…/lilie-head.html python3 build.py --out dist/ve-jmenu-lilie
```

- `CLEAN_URLS=1` – stránky jako `osa/index.html`, odkazy od kořene webu, bez `robots.txt` a `404.html` (platí ty hlavního webu).
- `HEAD_SNIPPET` – HTML do `<head>` (GTM, cookie lišta, Ahrefs) – soubor drží repo `memoriae-loci`.
- Nahoře je lišta Memoriae Loci s přepínačem projektů (`ML_PROJECTS` v `build.py` – držet ve shodě se `src/lib/projects.ts` v `memoriae-loci`).
- Po pushi sem je potřeba znovu spustit deploy `memoriae-loci` (workflow_dispatch), jinak se změny na memoriaeloci.cz neprojeví.

Jednorázově v repu: **Settings → Pages → Build and deployment → Source: GitHub Actions**.

## Licence a atribuce

Ikony: [Lucide](https://lucide.dev) (ISC). Písmo: Barlow a Barlow Condensed (SIL OFL 1.1, `src/fonts/OFL-Barlow.txt`). Kresby a strany kronik: Kronika dívčí družiny Racků, Horní Růžodol – Severočeské muzeum v Liberci (zveřejnění povoleno).
