# Belgü

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24792708.svg)](https://doi.org/10.5281/zenodo.24792708)

A catalogue of Old Turkic runic inscriptions in English, Turkish, Kazakh and Russian: <https://belgu.org/>.

It brings together 750 inscriptions and shows every published edition of each side by side. The sources:

- 301 objects from Türik Bitig (bitig.kz), from a copy of the site saved in July 2020
- 688 entries from the Turkic Academy's *Türk Bitig Yazıtları Kataloğu*
- 23 inscriptions from *A Database of Turkic Runiform Inscriptions* (Uppsala), ed. László Károly and Julian Rentzsch
- 87 monuments from the catalogue of runic monuments of Gorno-Altai, the Irk Bitig from VATEC and 13 runic manuscripts
  in the British Library
- a register of 775 runic finds and a bibliography of 2,387 references, compiled for this edition

Belgü is independent of its sources and credits each one wherever it is used. It gives no readings of its own, and
every item on a page can be traced to its source record and file. Digital Turfan Archive images are linked, not copied.

## Downloads

- **Offline copy.** Each [release](../../releases) has `belgu-offline-<date>.zip`: the whole site as static files.
  Unzip it and open `index.html`.
- **Build data.** The source data the site is built from is on Zenodo:
  [doi:10.5281/zenodo.24792708](https://doi.org/10.5281/zenodo.24792708).

## Building

Unzip the build data in the repository root, then:

```bash
uv run --python 3.12 --with-requirements requirements.txt python build/build.py --public
```

The site is written to `dist/`. [CONTRIBUTING.md](CONTRIBUTING.md) covers previewing, where things are in the code,
and the ground rules for changes.

## How it works

- **One reader per inscription.** Every edition (bitig.kz, the catalogue, Uppsala, VATEC) is aligned line by line.
  Readers choose which edition supplies the runic and the transcription, and up to four translations.
- **Runic as Unicode.** bitig.kz and the catalogue store runic as keys of their own fonts. The build maps them to
  Unicode Old Turkic (U+10C00–10C48), checked against three published sign tables. Lines with a sign whose value is
  disputed are shown in the original font, marked ◇. The stored strings are never altered.
- **Traceable.** Every reader line carries its record id. Each page ends with its sources (raw files, URLs, catalogue
  pages), and `dist/idx/images.json` gives every image's source, raw file and licence. `MISSING.md` lists what is
  missing or uncertain.
- **Map.** A self-contained SVG map with no tile servers, on a Natural Earth 1:50m basemap. Finds are drawn by how
  precisely their place is known; those known only by region are listed instead.

## Licence

The code is under the MIT License (see [LICENSE](LICENSE)). Texts, readings, translations, images and data stay under
their sources' terms, as credited on the site. Noto Sans Old Turkic is under the SIL Open Font License 1.1 and Natural
Earth is in the public domain.
