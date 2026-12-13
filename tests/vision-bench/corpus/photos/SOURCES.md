# Photo sources (vision benchmark corpus)

Openly licensed high-detail images from Wikimedia Commons, downloaded **once** on 2026-12-12 and committed. They are
never fetched while a benchmark runs. Licence and author are taken from the Commons API (`imageinfo`/`extmetadata`) on
the retrieval date. Every file was decoded and resized inside the check_cep test image (Chromium,
`generate/resize-photo.mjs`): long side at most 2560 px, JPEG quality 90; when a file would exceed 1.5 MB the long side
was reduced in 256 px steps (noted below).

| File | Commons file page | Licence | Author | Original | Transform |
|---|---|---|---|---|---|
| `p01-apollo11-crew.jpg` | [Apollo 11 Crew.jpg](https://commons.wikimedia.org/wiki/File:Apollo_11_Crew.jpg) | Public domain | NASA | 4200×3300 JPEG | resize → 2560×2011, JPEG q90 |
| `p02-apollo11-crew-nara.jpg` | [Photograph of the Apollo 11 Crew - NARA - 4957611.jpg](https://commons.wikimedia.org/wiki/File:Photograph_of_the_Apollo_11_Crew_-_NARA_-_4957611.jpg) | Public domain | NARA (author not given) | 2800×2149 JPEG | resize → 2560×1965, JPEG q90 |
| `p03-apollo13-crew.jpg` | [Apollo 13 - Prime Crew Portrait (S69-62224).jpg](https://commons.wikimedia.org/wiki/File:Apollo_13_-_Prime_Crew_Portrait_(S69-62224).jpg) | Public domain | NASA Johnson Space Center | 4104×3283 JPEG | resize → 2560×2048, JPEG q90 |
| `p04-osm-kuala-lumpur.jpg` | [OpenStreetMap Carto Central Kuala Lumpur z15 2026.webp](https://commons.wikimedia.org/wiki/File:OpenStreetMap_Carto_Central_Kuala_Lumpur_z15_2026.webp) | CC0 (map data © OpenStreetMap contributors) | Commons uploader | 1800×1300 WebP | WebP → JPEG q90, size unchanged |
| `p05-usgs-tesla-quadrangle.jpg` | [Topographic map of the California Tesla Quadrangle.jpg](https://commons.wikimedia.org/wiki/File:Topographic_map_of_the_California_Tesla_Quadrangle.jpg) | Public domain | USGS (E. M. Douglass, R. B. Marshall et al., 1905) | 3010×3586 JPEG | resize → 1719×2048 (long side 2048 for the 1.5 MB budget), JPEG q90 |
| `p06-bruegel-childrens-games.jpg` | [Pieter Bruegel the Elder - Children’s Games - Google Art Project.jpg](https://commons.wikimedia.org/wiki/File:Pieter_Bruegel_the_Elder_-_Children%E2%80%99s_Games_-_Google_Art_Project.jpg) | Public domain | Pieter Bruegel the Elder | 6567×4770 JPEG | resize → 2304×1674 (long side 2304 for the 1.5 MB budget), JPEG q90 |
| `p07-bruegel-dutch-proverbs.jpg` | [Pieter Brueghel the Elder - The Dutch Proverbs - Google Art Project.jpg](https://commons.wikimedia.org/wiki/File:Pieter_Brueghel_the_Elder_-_The_Dutch_Proverbs_-_Google_Art_Project.jpg) | Public domain | Pieter Bruegel the Elder | 5649×4000 JPEG | resize → 2304×1631 (long side 2304 for the 1.5 MB budget), JPEG q90 |
| `p08-bosch-garden.jpg` | [The Garden of Earthly Delights by Bosch High Resolutioncrop.jpg](https://commons.wikimedia.org/wiki/File:The_Garden_of_Earthly_Delights_by_Bosch_High_Resolutioncrop.jpg) | Public domain | Hieronymus Bosch | 2293×1382 JPEG | re-encoded JPEG q90, size unchanged |
| `p09-amsterdam-market.jpg` | [2023 Amsterdam - a fruit market stall at the Albert Cuyp market … .tif](https://commons.wikimedia.org/wiki/File:2023_Amsterdam_-_a_fruit_market_stall_at_the_Albert_Cuyp_market_in_the_sunlight_with_a_lot_of_city_people_walking_and_shopping_-_free_download_photo_in_Dutch_street_photography_by_Fons_Heijnsbroek,_Netherlands.tif) | CC0 | Fons Heijnsbroek | 3307×2480 TIFF | Commons' 1920 px JPEG rendering of the TIFF (server side), re-encoded JPEG q90, 1920×1440 |
| `p10-iss-night-earth.jpg` | [ISS030-E-288989 - View of Earth.jpg](https://commons.wikimedia.org/wiki/File:ISS030-E-288989_-_View_of_Earth.jpg) | Public domain | Earth Science and Remote Sensing Unit, NASA Johnson Space Center | 4256×2832 JPEG | resize → 2560×1703, JPEG q90 |

Budget check: every file ≤ 1.5 MB, 9.7 MB in total (≤ 15 MB).

Visual check (2026-12-12): `p01` and `p02` show the same exposure of the Apollo 11 crew (other scan: different colour,
grain, crop and scale), so a template cut from one and searched in the other is a valid "rescan" case.

The NASA crew portraits are official portraits of public figures; no private person is depicted in a recognisable
close-up except as part of a public street scene (`p09`, CC0).
