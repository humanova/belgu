# Missing and uncertain (generated 2026-12-08 by site/build/build.py)

## Finds
- 750 finds: 301 bitig objects, 381 catalogue-only entries (TB), 2 Uppsala-only inscriptions. Catalogue entries describing a bitig object are merged into that object (315 links).
- 217 finds have no text lines in the corpus.
- Region of catalogue-only finds comes from the gazetteer; 0 fell back to a rule by catalogue volume.

## Coordinates
- exact 69 (bitig description or Uppsala data sheet), site 326, district 229, province 43, country 1, region centre only 18.
- Geocoding uses the hand-made gazetteer `site/build/gazetteer.json` (coordinates from general geographic knowledge, not surveyed); approximate points are drawn as hollow rings and collapsed per shared centre.

## Lead images
- 450 finds lead with a black-and-white drawing / copy / estampage; 114 with a photo (no drawing available); 186 without a lead image (no image, or only poor ones such as maps or book pages).
- Choice is automatic (`site/build/bwpick.py`: greyscale, paper-white share, contrast, size); overrides in `site/build/lead_override.json`.

## Runic → Unicode
- bitig: 1550 of 1655 lines as Unicode; **105 lines in 16 objects** shown in the original bitig font (◇): they contain `k` (◁) or `c` (□), whose sound values the sources dispute.
- Catalogue and Uppsala lines (corpus table `runic_unicode`): high 247, none 136, low 92, medium 35, shape 5. Low / shape lines are shown dimmed with ? / ◇.

Objects with ◇ lines: 14 (3), 15 (20), 16 (22), 17 (21), 18 (3), 23 (5), 24 (5), 25 (1), 33 (2), 43 (2), 47 (1), 50 (1), 60 (1), 160 (16), 161 (1), 303 (1)

## Cross-links
- 279 of 301 bitig objects linked to at least one other source; 22 without a link:
  - oid 32 (Orhon): Doloodoyn stele and inscription
  - oid 66 (Yenisei): Inscription on silver utensil
  - oid 102 (Orhon): “Gurvan Mandal” inscriptions
  - oid 144 (Turfan): M... (TM 407)
  - oid 151 (Turfan): MIK III 34b (T II T 20)
  - oid 153 (Turfan): T II T 14
  - oid 157 (Turfan): MIK III 200 (T II D 169)
  - oid 158 (Orhon): Baibalyq fortress
  - oid 166 (Kazakstan): Inscription on a stone implement found in Zhuban tobe
  - oid 175 (Orhon): “Ongot” Memorial Complex
  - oid 176 (Orhon): “Muhar” Memorial Complex
  - oid 177 (Orhon): Dayan Memorial Complex
  - oid 178 (Kazakstan): Qozy-Korpesh and Bayan sulu tomb
  - oid 188 (Altai): Bichiktoo-Bum VI
  - oid 199 (Altai): Tuekta II
  - oid 271 (Orhon): Biger Turkic inscription
  - oid 272 (Orhon): “Khogne Tarny” burial mound carved sculpture
  - oid 274 (Fergana): The inscription on a hum of Fergana
  - oid 275 (Orhon): Tsahir rock inscriptions
  - oid 276 (Orhon): Khanan Khad inscriptions of Yamaan Us gorge
  - oid 314 (Fergana): Turkic text in the Sogdian document
  - oid 315 (Orhon): «Tehtiin gol» inscriptions
- 1 links rest on name similarity only; worth a spot check. Manual links and vetoes: `site/build/crosslinks_manual.json`.

## Register
- Runic finds register: 743 finds matched; 66 finds outside the corpus have pages without readings. Status: accepted (catalogued) 656, accepted 36, unclear 20, in bitig.kz runic section (not in the TB catalogue) 18, disputed 13, — 7.
- 82 finds have no coordinates and are not drawn on the map (listed by region).
- 15 register finds left out (`site/build/excluded_finds.json`): claims the literature does not support, or signs that are not Turkic runic:
  - RF-NEW-Bekilli_Gktrk_inscriptions: Anatolia; amateur claim shown in an exhibition, press only, no publication (TBYK II p. 457; Sahin 2025)
  - RF-NEW-Binbir_Kilise_runic_signs: Anatolia; press report of possible tamgas, no publication or reading (TBYK II p. 457; Sahin 2025)
  - RF-NEW-Cunni_Maaras_signs: Anatolia; Oghuz tamgas with a few letter-like signs, some matching only the Szekely script; no Turkological edition (TBYK II p. 457; Sahin 2025)
  - RF-NEW-Esatl_rock_inscriptions: Anatolia; single author's claim, dated by him to the 2nd c. AD, no independent assessment (TBYK II p. 457; Sahin 2025)
  - RF-NEW-Karata_Saryar_signs: Anatolia; Oghuz tamgas, not script (Vary/Kosay)
  - RF-NEW-Kazman_Kktrk_harfli_inscriptions: Anatolia; mentioned without any epigraphic study (TBYK II p. 457; Sahin 2025)
  - RF-NEW-Salihler_Gdl_inscriptions: Anatolia; single author's claim and press statements, no independent assessment (TBYK II p. 457; Sahin 2025)
  - RF-NEW-Savatra_Trkopol_inscription: Anatolia; Greek alphabet, per the excavator (I. Isik, 2022)
  - RF-NEW-Savatra_runic_prayer_healing_inscription: Anatolia; press only, reading by a non-Turkologist (TBYK II p. 457; Sahin 2025)
  - RF-NEW-Askheme_stone_Jabrayil: Caucasus; a blog report only, never read or published
  - RF-NEW-Garga_Dashi_Gargadashy_rock_inscriptions: Caucasus; amateur claim in popular press, no scholarly edition
  - RF-NEW-Iran_Transcaucasia_readable_runic_writin: Iran/Transcaucasia; one sentence in a survey, no site, image or reading
  - RF-NEW-Mingachevir_runic_marks: Caucasus; fringe claim; the known writing at Mingachevir is Caucasian Albanian
  - RF-NEW-Bodrog_Alsb_tuyere_fragment: Hungary; Szekely-Hungarian rovas, not Turkic runic
  - RF-NEW-Semikarakorsk_brick_signs: Don; builders' marks or tamgas on bricks, not script

## Whereabouts: sources differ
- 3 finds whose sources disagree on where the object is. Their pages show the dated statements behind a ≠ button; Belgü does not decide between them (`site/build/sources/whereabouts.json`).
- E-40 Tasheba inscriptions: 2026 held at Minusinsk museum, exhibition hall (Turkic Academy catalogue); 2021 3D model made at Minusinsk museum (RSSDA 3D model VE1079); 1973–75 not found in the museum (bitig.kz after Vasilyev 1983).
- E-56 Malinovka inscriptions: 2026 held at Minusinsk museum, exhibition hall (Turkic Academy catalogue); 2021 3D model made at Minusinsk museum (RSSDA 3D model VE1083); 1983 lost (bitig.kz after Vasilyev 1983).
- E-71 «Podkuninskoe»: 2026 lost (Turkic Academy catalogue); 2026 3D model made at Kunstkamera (RSSDA 3D model VE1460; probable match); ≤2020 held at State Hermitage, inv. 2564-1 (bitig.kz).

## Literature
- 2387 references in the bibliography (from `corpus/curation/runic_literature.csv`; catalogue-derived items were split automatically and may be merged or split wrongly).
- 720 finds list register publications; 2 fall back to the catalogue’s own list.

## Images
- 288 gallery images referenced by bitig pages are not in the corpus copy (mirror + Wayback): pictures 288.
- audit.json: 477 bitig files missing in total (incl. thumbnails), 66 external references.
- Catalogue images: 1186 extracted for 579 entries.

## Texts and descriptions
- 301 bitig objects lack a Definition in some language: 1 (missing tr); 2 (missing tr); 3 (missing tr); 4 (missing tr); 5 (missing tr); 6 (missing tr); 7 (missing tr); 8 (missing tr); 9 (missing tr); 10 (missing tr); 11 (missing tr); 12 (missing tr); 13 (missing tr); 14 (missing tr); 15 (missing tr); 16 (missing tr); 17 (missing tr); 18 (missing tr); 19 (missing tr); 20 (missing tr); 21 (missing tr); 22 (missing tr); 23 (missing tr); 24 (missing tr); 25 (missing tr); 26 (missing tr); 27 (missing tr); 28 (missing tr); 29 (missing tr); 30 (missing tr); 31 (missing tr); 32 (missing tr); 33 (missing tr); 34 (missing tr); 35 (missing tr); 36 (missing tr); 37 (missing tr); 38 (missing tr); 39 (missing tr); 40 (missing tr); 41 (missing tr); 42 (missing tr); 43 (missing tr); 44 (missing tr); 45 (missing tr); 46 (missing tr); 47 (missing tr); 48 (missing tr); 49 (missing tr); 50 (missing tr); 51 (missing tr); 52 (missing tr); 53 (missing tr); 54 (missing tr); 55 (missing tr); 56 (missing tr); 57 (missing tr); 58 (missing tr); 59 (missing tr); 60 (missing tr); 61 (missing tr); 62 (missing tr); 63 (missing tr); 64 (missing tr); 65 (missing tr); 66 (missing tr); 67 (missing tr); 68 (missing tr); 69 (missing tr); 70 (missing tr); 71 (missing tr); 72 (missing tr); 73 (missing tr); 74 (missing tr); 75 (missing tr); 76 (missing tr); 77 (missing tr); 78 (missing tr); 79 (missing tr); 80 (missing tr); 81 (missing tr); 82 (missing tr); 83 (missing tr); 84 (missing tr); 85 (missing tr); 86 (missing tr); 87 (missing tr); 88 (missing tr); 89 (missing tr); 90 (missing tr); 91 (missing tr); 92 (missing tr); 93 (missing tr); 94 (missing tr); 95 (missing tr); 96 (missing tr); 97 (missing tr); 98 (missing tr); 99 (missing tr); 100 (missing tr); 101 (missing tr); 102 (missing tr); 103 (missing tr); 104 (missing tr); 105 (missing tr); 106 (missing tr); 107 (missing tr); 108 (missing tr); 109 (missing tr); 110 (missing tr); 111 (missing tr); 112 (missing tr); 113 (missing tr); 114 (missing tr); 115 (missing tr); 116 (missing tr); 117 (missing tr); 118 (missing tr); 119 (missing tr); 120 (missing tr); 121 (missing tr); 122 (missing tr); 123 (missing tr); 124 (missing tr); 125 (missing tr); 126 (missing tr); 127 (missing tr); 128 (missing tr); 129 (missing tr); 130 (missing tr); 131 (missing tr); 132 (missing tr); 133 (missing tr); 134 (missing tr); 135 (missing tr); 136 (missing tr); 137 (missing tr); 138 (missing tr); 139 (missing tr); 140 (missing tr); 141 (missing tr); 142 (missing tr); 143 (missing tr); 144 (missing tr); 145 (missing tr); 146 (missing tr); 147 (missing tr); 149 (missing tr); 151 (missing tr); 153 (missing tr); 157 (missing tr); 158 (missing tr); 159 (missing tr); 160 (missing tr); 161 (missing tr); 162 (missing tr); 163 (missing tr); 164 (missing tr); 165 (missing tr); 166 (missing tr); 173 (missing tr); 175 (missing tr); 176 (missing tr); 177 (missing tr); 178 (missing tr); 179 (missing tr); 182 (missing tr); 183 (missing tr); 184 (missing tr); 185 (missing tr); 186 (missing tr); 187 (missing tr); 188 (missing tr); 189 (missing tr); 190 (missing tr); 191 (missing tr); 192 (missing tr); 193 (missing tr); 194 (missing tr); 195 (missing tr); 196 (missing tr); 197 (missing tr); 198 (missing tr); 199 (missing tr); 200 (missing tr); 201 (missing tr); 202 (missing tr); 203 (missing tr); 204 (missing tr); 205 (missing tr); 206 (missing tr); 207 (missing tr); 208 (missing tr); 209 (missing tr); 210 (missing tr); 211 (missing tr); 212 (missing tr); 213 (missing tr); 214 (missing tr); 215 (missing tr); 216 (missing tr); 217 (missing tr); 218 (missing tr); 219 (missing tr); 220 (missing tr); 221 (missing tr); 222 (missing tr); 223 (missing tr); 224 (missing tr); 225 (missing tr); 226 (missing tr); 227 (missing tr); 228 (missing tr); 229 (missing tr); 230 (missing tr); 231 (missing tr); 232 (missing tr); 233 (missing tr); 234 (missing tr); 235 (missing tr); 236 (missing tr); 237 (missing tr); 238 (missing tr); 239 (missing tr); 240 (missing tr); 241 (missing tr); 242 (missing tr); 243 (missing tr); 244 (missing tr); 245 (missing tr); 246 (missing tr); 247 (missing tr); 248 (missing tr); 249 (missing tr); 250 (missing tr); 251 (missing tr); 252 (missing tr); 253 (missing tr); 254 (missing tr); 255 (missing tr); 256 (missing tr); 257 (missing tr); 258 (missing tr); 259 (missing tr); 260 (missing tr); 261 (missing tr); 262 (missing tr); 263 (missing tr); 264 (missing tr); 265 (missing tr); 266 (missing tr); 267 (missing tr); 268 (missing tr); 269 (missing tr); 270 (missing tr); 271 (missing tr); 272 (missing tr); 273 (missing tr); 274 (missing tr); 275 (missing tr); 276 (missing tr); 277 (missing tr); 278 (missing tr); 279 (missing tr); 280 (missing tr); 281 (missing tr); 282 (missing tr); 283 (missing tr); 284 (missing tr); 285 (missing tr); 286 (missing tr); 287 (missing tr); 288 (missing tr); 289 (missing tr); 290 (missing tr); 291 (missing tr); 292 (missing tr); 293 (missing tr); 294 (missing tr); 295 (missing tr); 296 (missing tr); 297 (missing tr); 298 (missing tr); 299 (missing tr); 300 (missing tr); 301 (missing tr); 302 (missing tr); 303 (missing tr); 304 (missing tr); 305 (missing tr); 306 (missing tr); 307 (missing tr); 308 (missing tr); 309 (missing tr); 311 (missing tr); 312 (missing tr); 313 (missing tr); 314 (missing tr); 315 (missing tr); 316 (missing tr); 317 (missing en, ru, tr)
- Catalogue-only finds have Turkish translations only (the catalogue’s Tercümesi).

## Name-only links (for review)
- oid 186 → TB-439 (1.0): name 'bichiktu boom iv' ~ 'bichiktu boom iv'
## Catalogue plates to review

Photos in the plates appendix of a catalogue volume whose caption did not match one catalogue entry exactly. They are not shown on any page.

- PDF page index 422, xref 44749: “Altın taj. Bilge Kağan anıt-külliyesi (Dovdoyin Bayar)” (model review: none (Photo shows a gold crown from the Bilge Kağan complex, not an inscription.); candidates: TB-11)

## Gorno-Altai catalogue (Frankfurt) not matched

A-numbers of the Runic Monuments of Gorno-Altai site whose name matched no Altai find exactly (or several):

- A-44 Kalbak-Tash XXI
- A-85 Inegen I (2 candidates)
- A-88 Tuekta IV (7 candidates)

## Runic manuscripts in the British Library not in the edition

- none

## Catalogue image checks

Finds with more than 8 catalogue images or with images outside their entry's pages:

- TB-12: 9 catalogue images (2 from plates)
- TB-15: 15 catalogue images (0 from plates)
- TB-18: 12 catalogue images (1 from plates)
- TB-215: 9 catalogue images (0 from plates)
