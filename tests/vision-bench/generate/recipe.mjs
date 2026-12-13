// Corpus recipe (spec 032, T023): the hand-authored source of every scenario and
// case. generate.mjs renders the scenario pages, cuts the templates, derives the
// expected click points from the DOM (ui) or from the photo geometry (photo) and
// writes corpus/manifest.json. Expected answers are never measured with the
// engine under test.
//
// Coordinates of photo details (`rect`) are in the 1600 px wide `base` render of
// their page (x, y, width, height); generate.mjs maps them into other renders
// through the photo's natural size.

export const CORPUS_VERSION = '1.0.0';

export const VIEWPORTS = {
  ui: { width: 1280, height: 720 },
  photo: { width: 1600, height: 1000 },
};

// Render variants. `scale` is the display scale relative to `base`, which is
// the expected scale of a template cut from `base` and found in this render.
export const VARIANTS = {
  base: { classes: [], css: '', scale: 1.0 },
  dark: { classes: ['dark'], css: '', scale: 1.0 },
  aa: { classes: ['aa'], css: '', scale: 1.0 },
  covered: { classes: ['covered'], css: '', scale: 1.0 },
  z090: { classes: [], css: 'html { zoom: 0.9; }', scale: 0.9 },
  z110: { classes: [], css: 'html { zoom: 1.1; }', scale: 1.1 },
  z125: { classes: [], css: 'html { zoom: 1.25; }', scale: 1.25 },
  s90: { classes: ['s90'], css: '', scale: 0.9 },
  s110: { classes: ['s110'], css: '', scale: 1.1 },
  twin: { classes: ['twin'], css: '', scale: 1.0 },
  // P2 shown so that the crew has the size of P1's base render (calibration in
  // generate/calibrate-rescan.mjs, result below), so the expected scale is 1.0.
  rescan: { classes: ['rescan'], css: 'html { --rescan-width: RESCAN_WIDTHpx; }', scale: 1.0 },
};

// From generate/calibrate-rescan.mjs (2026-12-12): display width at which P2's
// crew matches P1's base render (NCC 0.964 Collins, 0.967 Aldrin), and the face
// rectangles in that render; the crops were compared with the P1 templates by
// eye (same face, same position and size).
export const RESCAN = {
  width: 1478,
  collins: { x: 678, y: 149, width: 150, height: 180 },
  aldrin: { x: 1065, y: 383, width: 160, height: 180 },
};

const UI_PROJECT = { license: 'project-own', family: 'ui', origin: null };
const PHOTO = 'Wikimedia Commons download, resized once (corpus/photos/SOURCES.md)';

export const SCENARIOS = [
  // development
  { id: 'ui-toolbar', split: 'dev', source: 'tests/vision-bench/scenarios/ui-toolbar.html', provenance: 'project-own page, spec 032', ...UI_PROJECT },
  { id: 'ui-grid', split: 'dev', source: 'tests/vision-bench/scenarios/ui-grid.html', provenance: 'project-own page, spec 032', ...UI_PROJECT },
  { id: 'login', split: 'dev', source: 'tests/fixtures/tc_vision_example_login/pages/login.html', provenance: 'project fixture, spec 004', ...UI_PROJECT },
  { id: 'form', split: 'dev', source: 'tests/fixtures/tc_vision_example_form/pages/form.html', provenance: 'project fixture, spec 004', ...UI_PROJECT },
  { id: 'console', split: 'dev', source: 'tests/fixtures/tc_vision_example_console/pages/console.html', provenance: 'project fixture, spec 004', ...UI_PROJECT },
  { id: 'lab-adjacent', split: 'dev', source: 'playground/check-cep-vision-lab/fixtures/adjacent-action-buttons.html', provenance: 'vision lab fixture', ...UI_PROJECT },
  { id: 'lab-login', split: 'dev', source: 'playground/check-cep-vision-lab/fixtures/practice-inspired-login.html', provenance: 'vision lab fixture', ...UI_PROJECT },
  photo('photo-apollo11', 'dev', 'p01-apollo11-crew.jpg', 'Apollo_11_Crew.jpg', 'NASA', 'public-domain', 'resize 4200x3300 -> 2560x2011, JPEG q90; P2 (p02-apollo11-crew-nara.jpg, NARA, public domain, resize 2800x2149 -> 2560x1965) shown as the rescan variant'),
  photo('photo-osm-kl', 'dev', 'p04-osm-kuala-lumpur.jpg', 'OpenStreetMap_Carto_Central_Kuala_Lumpur_z15_2026.webp', 'Commons uploader; map data © OpenStreetMap contributors', 'CC0-1.0', 'WebP 1800x1300 -> JPEG q90'),
  photo('photo-bruegel-games', 'dev', 'p06-bruegel-childrens-games.jpg', 'Pieter_Bruegel_the_Elder_-_Children%E2%80%99s_Games_-_Google_Art_Project.jpg', 'Pieter Bruegel the Elder', 'public-domain', 'resize 6567x4770 -> 2304x1674, JPEG q90'),
  photo('photo-bosch-garden', 'dev', 'p08-bosch-garden.jpg', 'The_Garden_of_Earthly_Delights_by_Bosch_High_Resolutioncrop.jpg', 'Hieronymus Bosch', 'public-domain', 're-encoded JPEG q90, 2293x1382'),
  photo('photo-amsterdam-market', 'dev', 'p09-amsterdam-market.jpg', '2023_Amsterdam_-_a_fruit_market_stall_at_the_Albert_Cuyp_market_in_the_sunlight_with_a_lot_of_city_people_walking_and_shopping_-_free_download_photo_in_Dutch_street_photography_by_Fons_Heijnsbroek,_Netherlands.tif', 'Fons Heijnsbroek', 'CC0-1.0', 'Commons 1920 px JPEG rendering of the TIFF, re-encoded JPEG q90'),
  // held-out
  { id: 'ui-dashboard', split: 'heldout', source: 'tests/vision-bench/scenarios/ui-dashboard.html', provenance: 'project-own page, spec 032', ...UI_PROJECT },
  { id: 'lab-admin', split: 'heldout', source: 'playground/check-cep-vision-lab/fixtures/colorful-admin-console.html', provenance: 'vision lab fixture', ...UI_PROJECT },
  photo('photo-apollo13', 'heldout', 'p03-apollo13-crew.jpg', 'Apollo_13_-_Prime_Crew_Portrait_(S69-62224).jpg', 'NASA Johnson Space Center', 'public-domain', 'resize 4104x3283 -> 2560x2048, JPEG q90'),
  photo('photo-usgs-tesla', 'heldout', 'p05-usgs-tesla-quadrangle.jpg', 'Topographic_map_of_the_California_Tesla_Quadrangle.jpg', 'USGS (E. M. Douglass, R. B. Marshall et al., 1905)', 'public-domain', 'resize 3010x3586 -> 1719x2048, JPEG q90'),
  photo('photo-bruegel-proverbs', 'heldout', 'p07-bruegel-dutch-proverbs.jpg', 'Pieter_Brueghel_the_Elder_-_The_Dutch_Proverbs_-_Google_Art_Project.jpg', 'Pieter Bruegel the Elder', 'public-domain', 'resize 5649x4000 -> 2304x1631, JPEG q90'),
  photo('photo-iss-night', 'heldout', 'p10-iss-night-earth.jpg', 'ISS030-E-288989_-_View_of_Earth.jpg', 'NASA Johnson Space Center (Earth Science and Remote Sensing Unit)', 'public-domain', 'resize 4256x2832 -> 2560x1703, JPEG q90'),
];

function photo(id, split, file, commonsName, author, license, transform) {
  return {
    id, split, source: `tests/vision-bench/scenarios/${id}.html`, provenance: PHOTO, license, family: 'photo',
    origin: { url: `https://commons.wikimedia.org/wiki/File:${commonsName}`, author, retrieved: '2026-12-12', transform, file: `photos/${file}` },
  };
}

// Detail rectangles in the base render of each photo page (1600 px wide).
const D = {
  collins: [700, 190, 150, 180], armstrong: [310, 410, 160, 180], aldrin: [1090, 420, 160, 180],
  collinsFlag: [906, 450, 118, 86], collinsLogo: [640, 496, 70, 54],
  klLabel: [652, 530, 100, 30], klIcon: [1240, 590, 22, 22],
  gamesFigures: [840, 620, 80, 110], gamesWindow: [930, 150, 50, 70],
  boschBerry: [790, 320, 110, 160], boschFace: [1060, 350, 120, 130], boschBird: [600, 160, 140, 140],
  marketSign: [586, 236, 68, 34], marketOrange: [1188, 600, 40, 40], marketCrate: [800, 750, 210, 100],
  lovell: [360, 320, 140, 160], mattingly: [680, 390, 140, 170], haise: [1080, 510, 150, 170],
  livermore: [192, 356, 112, 32], junction: [470, 300, 90, 70],
  pavilion: [660, 430, 230, 90], riverGirl: [1136, 326, 68, 108],
  cityLights: [784, 650, 60, 50], orangePanel: [1066, 196, 100, 66],
};

// A scale case always lists its true scale in options.scales: the outcome table
// demands the expected scale step (± 0.015), so a target at a scale the options
// do not allow would have no correct answer (generate.mjs rejects such cases).
//
// Case list. Fields: id, lane, caseTypes, shot (render variant of the case's own
// scenario), template, target (found lane; default: where the template was cut),
// clickTarget (click-offset cases), options, regionAround (pad in px: the generator
// writes a region of the target rectangle plus this pad into the options),
// expectedReason (invalid lane).
export const CASES = [
  // ---- ui-toolbar (dev) ----
  { id: 'ui-toolbar-01', lane: 'found', caseTypes: ['similar-colors'], shot: 'base', template: { sel: '#btn-delete' } },
  { id: 'ui-toolbar-02', lane: 'found', caseTypes: ['similar-colors'], shot: 'base', template: { sel: '#btn-remove' } },
  { id: 'ui-toolbar-03', lane: 'found', caseTypes: ['similar-shapes'], shot: 'base', template: { sel: '#ic-circle-dot' } },
  { id: 'ui-toolbar-04', lane: 'found', caseTypes: ['similar-shapes'], shot: 'base', template: { sel: '#ic-rounded' } },
  { id: 'ui-toolbar-05', lane: 'ambiguous', caseTypes: ['crowded'], shot: 'base', template: { sel: '.edit', nth: 0 } },
  { id: 'ui-toolbar-06', lane: 'found', caseTypes: ['region', 'crowded'], shot: 'base', template: { sel: '.edit', nth: 0 }, target: { sel: '.edit', nth: 1 }, regionAround: 30 },
  { id: 'ui-toolbar-07', lane: 'found', caseTypes: ['click-offset'], shot: 'base', template: { sel: '#opt-notify' }, clickTarget: { sel: '#opt-notify-box' } },
  { id: 'ui-toolbar-08', lane: 'found', caseTypes: [], shot: 'base', template: { sel: '#btn-export' } },
  { id: 'ui-toolbar-09', lane: 'found', caseTypes: ['scale'], shot: 'z110', template: { sel: '#btn-export' }, options: { scales: [1.0, 1.1] } },
  { id: 'ui-toolbar-10', lane: 'found', caseTypes: ['scale'], shot: 'z125', template: { sel: '#btn-export' }, options: { scales: [1.0, 1.25] } },
  { id: 'ui-toolbar-11', lane: 'found', caseTypes: ['scale'], shot: 'z090', template: { sel: '#btn-export' }, options: { scales: [0.9, 1.0] } },
  { id: 'ui-toolbar-12', lane: 'found', caseTypes: ['theme'], shot: 'dark', template: { sel: '#btn-archive' } },
  { id: 'ui-toolbar-13', lane: 'found', caseTypes: ['theme', 'region'], shot: 'dark', template: { sel: '.edit', nth: 0 }, target: { sel: '.edit', nth: 2 }, regionAround: 30 },
  { id: 'ui-toolbar-14', lane: 'found', caseTypes: ['anti-aliasing'], shot: 'aa', template: { sel: '#btn-archive' } },
  { id: 'ui-toolbar-15', lane: 'found', caseTypes: ['occlusion'], shot: 'covered', template: { sel: '#btn-export' } },
  { id: 'ui-toolbar-16', lane: 'absent', caseTypes: [], shot: 'base', template: { scenario: 'ui-grid', sel: '#tile-target' } },
  { id: 'ui-toolbar-17', lane: 'invalid', caseTypes: [], shot: 'base', template: { special: 'transparent' }, expectedReason: 'invalid-template' },
  { id: 'ui-toolbar-18', lane: 'invalid', caseTypes: [], shot: 'base', template: { special: 'unreadable' }, expectedReason: 'unreadable-template' },
  { id: 'ui-toolbar-19', lane: 'invalid', caseTypes: ['region'], shot: 'base', template: { sel: '#btn-export' }, options: { region: { x: 300, y: 200, width: 60, height: 24 } }, expectedReason: 'invalid-size' },
  { id: 'ui-toolbar-20', lane: 'invalid', caseTypes: [], shot: 'base', template: { sel: '#btn-delete' }, options: { region: { x: 200, y: 200, width: 0, height: 60 } }, expectedReason: 'invalid-region' },
  { id: 'ui-toolbar-21', lane: 'invalid', caseTypes: [], shot: 'base', template: { sel: '#btn-delete' }, options: { fullPage: true, region: { x: 0, y: 0, width: 640, height: 360 } }, expectedReason: 'invalid-options' },
  // T030 hard-lane variants (similar controls under scale, theme and font smoothing).
  { id: 'ui-toolbar-22', lane: 'found', caseTypes: ['similar-shapes', 'theme'], shot: 'dark', template: { sel: '#ic-circle-dot' } },
  { id: 'ui-toolbar-23', lane: 'found', caseTypes: ['similar-colors', 'scale'], shot: 'z110', template: { sel: '#btn-delete' }, options: { scales: [1.0, 1.1] } },
  { id: 'ui-toolbar-24', lane: 'found', caseTypes: ['similar-shapes', 'scale'], shot: 'z125', template: { sel: '#ic-rounded' }, options: { scales: [1.0, 1.25] } },
  { id: 'ui-toolbar-25', lane: 'found', caseTypes: ['similar-colors', 'anti-aliasing'], shot: 'aa', template: { sel: '#btn-remove' } },
  // ---- ui-grid (dev, crowded) ----
  { id: 'ui-grid-01', lane: 'found', caseTypes: ['crowded', 'similar-shapes'], shot: 'base', template: { sel: '#tile-target .shape' } },
  { id: 'ui-grid-02', lane: 'ambiguous', caseTypes: ['crowded'], shot: 'base', template: { sel: '#twin-a' } },
  { id: 'ui-grid-03', lane: 'found', caseTypes: ['crowded', 'region'], shot: 'base', template: { sel: '#twin-a' }, target: { sel: '#twin-b' }, regionAround: 20 },
  { id: 'ui-grid-04', lane: 'found', caseTypes: ['crowded', 'scale'], shot: 'z110', template: { sel: '#tile-target' }, options: { scales: [1.0, 1.1] } },
  { id: 'ui-grid-05', lane: 'found', caseTypes: ['crowded', 'theme'], shot: 'dark', template: { sel: '#tile-target .shape' } },
  { id: 'ui-grid-06', lane: 'absent', caseTypes: ['similar-shapes'], shot: 'base', template: { scenario: 'ui-toolbar', sel: '#ic-notch' } },
  // T030 hard-lane variants.
  { id: 'ui-grid-07', lane: 'found', caseTypes: ['crowded', 'scale'], shot: 'z125', template: { sel: '#tile-target' }, options: { scales: [1.0, 1.25] } },
  { id: 'ui-grid-08', lane: 'found', caseTypes: ['crowded', 'scale'], shot: 'z090', template: { sel: '#tile-target' }, options: { scales: [0.9, 1.0] } },
  // ---- login fixture (dev) ----
  { id: 'login-01', lane: 'found', caseTypes: ['similar-shapes'], shot: 'base', template: { sel: '.form-group', nth: 0 } },
  { id: 'login-02', lane: 'found', caseTypes: ['similar-shapes'], shot: 'base', template: { sel: '.form-group', nth: 1 } },
  { id: 'login-03', lane: 'found', caseTypes: [], shot: 'base', template: { sel: '#signin-btn' } },
  { id: 'login-04', lane: 'found', caseTypes: ['click-offset'], shot: 'base', template: { sel: '.form-group', nth: 1 }, clickTarget: { sel: '#password' } },
  // ---- form fixture (dev) ----
  { id: 'form-01', lane: 'found', caseTypes: ['similar-shapes'], shot: 'base', template: { sel: '#row-name' } },
  { id: 'form-02', lane: 'found', caseTypes: ['similar-shapes'], shot: 'base', template: { sel: '#row-prename' } },
  { id: 'form-03', lane: 'found', caseTypes: ['click-offset'], shot: 'base', template: { sel: '#row-city' }, clickTarget: { sel: '#city-input' } },
  { id: 'form-04', lane: 'found', caseTypes: ['scale'], shot: 'z110', template: { sel: '#submit-btn' }, options: { scales: [1.0, 1.1] } },
  // ---- console fixture (dev) ----
  { id: 'console-01', lane: 'ambiguous', caseTypes: ['crowded'], shot: 'base', template: { sel: '.delete-btn', nth: 0 } },
  { id: 'console-02', lane: 'found', caseTypes: ['crowded', 'region'], shot: 'base', template: { sel: '.delete-btn', nth: 0 }, target: { sel: '#delete-right-2' }, regionAround: 24 },
  { id: 'console-03', lane: 'absent', caseTypes: [], shot: 'base', template: { scenario: 'form', sel: '#submit-btn' } },
  // ---- vision lab: adjacent action buttons (dev) ----
  { id: 'lab-adjacent-01', lane: 'found', caseTypes: ['similar-shapes', 'similar-colors'], shot: 'base', template: { sel: '.action', nth: 1 } },
  { id: 'lab-adjacent-02', lane: 'found', caseTypes: ['similar-shapes', 'similar-colors'], shot: 'base', template: { sel: '.action', nth: 0 } },
  { id: 'lab-adjacent-03', lane: 'absent', caseTypes: ['similar-colors'], shot: 'base', template: { scenario: 'ui-toolbar', sel: '#btn-export' } },
  // ---- vision lab: busy login (dev) ----
  { id: 'lab-login-01', lane: 'found', caseTypes: ['region'], shot: 'base', template: { sel: '#username' }, regionAround: 40 },
  { id: 'lab-login-02', lane: 'found', caseTypes: ['similar-shapes', 'region'], shot: 'base', template: { sel: '#password' }, regionAround: 40 },
  // ---- photo: Apollo 11 crew (dev) ----
  { id: 'photo-apollo11-01', lane: 'found', caseTypes: ['photo-detail', 'face'], shot: 'base', template: { rect: D.collins } },
  { id: 'photo-apollo11-02', lane: 'found', caseTypes: ['photo-detail', 'similar-shapes'], shot: 'base', template: { rect: D.collinsLogo } },
  { id: 'photo-apollo11-03', lane: 'found', caseTypes: ['photo-detail', 'similar-shapes'], shot: 'base', template: { rect: D.collinsFlag } },
  { id: 'photo-apollo11-04', lane: 'found', caseTypes: ['photo-detail', 'face', 'scale'], shot: 's110', template: { rect: D.armstrong }, options: { scales: [1.0, 1.1] } },
  { id: 'photo-apollo11-05', lane: 'found', caseTypes: ['photo-detail', 'face', 'scale'], shot: 's90', template: { rect: D.armstrong }, options: { scales: [0.9, 1.0] } },
  { id: 'photo-apollo11-06', lane: 'ambiguous', caseTypes: ['photo-detail', 'face'], shot: 'twin', template: { rect: D.aldrin, variant: 'twin' } },
  { id: 'photo-apollo11-07', lane: 'found', caseTypes: ['photo-detail', 'face', 'region'], shot: 'twin', template: { rect: D.aldrin, variant: 'twin' }, target: { img: 'b' }, regionAround: 60 },
  { id: 'photo-apollo11-08', lane: 'found', caseTypes: ['photo-detail', 'face', 'rescan'], shot: 'rescan', template: { rect: D.collins }, target: { rescan: 'collins' } },
  { id: 'photo-apollo11-09', lane: 'found', caseTypes: ['photo-detail', 'face', 'rescan'], shot: 'rescan', template: { rect: D.aldrin }, target: { rescan: 'aldrin' } },
  { id: 'photo-apollo11-10', lane: 'absent', caseTypes: ['photo-detail'], shot: 'base', template: { scenario: 'photo-bruegel-games', rect: D.gamesFigures } },
  // ---- photo: OSM Kuala Lumpur (dev) ----
  { id: 'photo-osm-kl-01', lane: 'found', caseTypes: ['photo-detail', 'map-icon'], shot: 'base', template: { rect: D.klLabel } },
  { id: 'photo-osm-kl-02', lane: 'found', caseTypes: ['photo-detail', 'map-icon', 'scale'], shot: 's110', template: { rect: D.klLabel }, options: { scales: [1.0, 1.1] } },
  { id: 'photo-osm-kl-03', lane: 'ambiguous', caseTypes: ['photo-detail', 'map-icon'], shot: 'twin', template: { rect: D.klLabel, variant: 'twin' } },
  { id: 'photo-osm-kl-04', lane: 'found', caseTypes: ['photo-detail', 'map-icon', 'region'], shot: 'twin', template: { rect: D.klLabel, variant: 'twin' }, target: { img: 'b' }, regionAround: 40 },
  { id: 'photo-osm-kl-05', lane: 'absent', caseTypes: ['photo-detail'], shot: 'base', template: { scenario: 'photo-amsterdam-market', rect: D.marketSign } },
  // ---- photo: Bruegel, Children's Games (dev) ----
  { id: 'photo-bruegel-games-01', lane: 'found', caseTypes: ['photo-detail', 'crowded'], shot: 'base', template: { rect: D.gamesFigures } },
  { id: 'photo-bruegel-games-02', lane: 'found', caseTypes: ['photo-detail', 'similar-shapes'], shot: 'base', template: { rect: D.gamesWindow } },
  { id: 'photo-bruegel-games-03', lane: 'found', caseTypes: ['photo-detail', 'crowded', 'scale'], shot: 's90', template: { rect: D.gamesFigures }, options: { scales: [0.9, 1.0] } },
  { id: 'photo-bruegel-games-04', lane: 'ambiguous', caseTypes: ['photo-detail', 'crowded'], shot: 'twin', template: { rect: D.gamesFigures, variant: 'twin' } },
  { id: 'photo-bruegel-games-05', lane: 'absent', caseTypes: ['photo-detail'], shot: 'base', template: { scenario: 'photo-bosch-garden', rect: D.boschFace } },
  // ---- photo: Bosch (dev) ----
  { id: 'photo-bosch-garden-01', lane: 'found', caseTypes: ['photo-detail', 'similar-colors'], shot: 'base', template: { rect: D.boschBerry } },
  { id: 'photo-bosch-garden-02', lane: 'found', caseTypes: ['photo-detail', 'face', 'scale'], shot: 's110', template: { rect: D.boschFace }, options: { scales: [1.0, 1.1] } },
  { id: 'photo-bosch-garden-03', lane: 'found', caseTypes: ['photo-detail', 'scale'], shot: 's90', template: { rect: D.boschBird }, options: { scales: [0.9, 1.0] } },
  { id: 'photo-bosch-garden-04', lane: 'ambiguous', caseTypes: ['photo-detail'], shot: 'twin', template: { rect: D.boschBerry, variant: 'twin' } },
  { id: 'photo-bosch-garden-05', lane: 'absent', caseTypes: ['photo-detail'], shot: 'base', template: { scenario: 'photo-bruegel-games', rect: D.gamesWindow } },
  // ---- photo: Amsterdam market (dev) ----
  { id: 'photo-amsterdam-market-01', lane: 'found', caseTypes: ['photo-detail'], shot: 'base', template: { rect: D.marketSign } },
  { id: 'photo-amsterdam-market-02', lane: 'found', caseTypes: ['photo-detail', 'crowded', 'similar-colors'], shot: 'base', template: { rect: D.marketOrange } },
  { id: 'photo-amsterdam-market-03', lane: 'found', caseTypes: ['photo-detail', 'crowded', 'similar-shapes'], shot: 'base', template: { rect: D.marketCrate } },
  { id: 'photo-amsterdam-market-04', lane: 'absent', caseTypes: ['photo-detail'], shot: 'base', template: { scenario: 'photo-osm-kl', rect: D.klLabel } },
  // ---- ui-dashboard (held-out) ----
  { id: 'ui-dashboard-01', lane: 'found', caseTypes: ['similar-colors'], shot: 'base', template: { sel: '#btn-approve' } },
  { id: 'ui-dashboard-02', lane: 'found', caseTypes: ['similar-colors'], shot: 'base', template: { sel: '#btn-accept' } },
  { id: 'ui-dashboard-03', lane: 'found', caseTypes: ['similar-shapes'], shot: 'base', template: { sel: '#bd-warn' } },
  { id: 'ui-dashboard-04', lane: 'ambiguous', caseTypes: ['crowded'], shot: 'base', template: { sel: '.details', nth: 0 } },
  { id: 'ui-dashboard-05', lane: 'found', caseTypes: ['region', 'crowded'], shot: 'base', template: { sel: '.details', nth: 0 }, target: { sel: '.details', nth: 2 }, regionAround: 20 },
  { id: 'ui-dashboard-06', lane: 'found', caseTypes: ['click-offset'], shot: 'base', template: { sel: '#opt-mute' }, clickTarget: { sel: '#opt-mute-box' } },
  { id: 'ui-dashboard-07', lane: 'found', caseTypes: ['scale'], shot: 'z110', template: { sel: '#btn-refresh' }, options: { scales: [1.0, 1.1] } },
  { id: 'ui-dashboard-08', lane: 'found', caseTypes: ['scale'], shot: 'z125', template: { sel: '#btn-refresh' }, options: { scales: [1.0, 1.25] } },
  { id: 'ui-dashboard-09', lane: 'found', caseTypes: ['theme'], shot: 'dark', template: { sel: '#bd-crit' } },
  { id: 'ui-dashboard-10', lane: 'found', caseTypes: ['anti-aliasing'], shot: 'aa', template: { sel: '#btn-approve' } },
  { id: 'ui-dashboard-11', lane: 'found', caseTypes: ['occlusion'], shot: 'covered', template: { sel: '#btn-refresh' } },
  { id: 'ui-dashboard-12', lane: 'absent', caseTypes: [], shot: 'base', template: { scenario: 'lab-admin', sel: '.secondary' } },
  { id: 'ui-dashboard-13', lane: 'invalid', caseTypes: [], shot: 'base', template: { special: 'transparent' }, expectedReason: 'invalid-template' },
  { id: 'ui-dashboard-14', lane: 'invalid', caseTypes: ['region'], shot: 'base', template: { sel: '#btn-refresh' }, options: { region: { x: 400, y: 300, width: 50, height: 20 } }, expectedReason: 'invalid-size' },
  { id: 'ui-dashboard-15', lane: 'invalid', caseTypes: [], shot: 'base', template: { sel: '#bd-ok' }, options: { region: { x: 300, y: 300, width: 80, height: 0 } }, expectedReason: 'invalid-region' },
  { id: 'ui-dashboard-16', lane: 'invalid', caseTypes: [], shot: 'base', template: { sel: '#bd-ok' }, options: { fullPage: true, region: 'main' }, expectedReason: 'invalid-options' },
  // T030 hard-lane variants.
  { id: 'ui-dashboard-17', lane: 'found', caseTypes: ['similar-colors', 'theme'], shot: 'dark', template: { sel: '#btn-accept' } },
  { id: 'ui-dashboard-18', lane: 'found', caseTypes: ['similar-shapes', 'scale'], shot: 'z125', template: { sel: '#bd-warn' }, options: { scales: [1.0, 1.25] } },
  // ---- vision lab: admin console (held-out) ----
  { id: 'lab-admin-01', lane: 'found', caseTypes: ['region'], shot: 'base', template: { sel: '.secondary' }, regionAround: 30 },
  { id: 'lab-admin-02', lane: 'ambiguous', caseTypes: ['crowded', 'region'], shot: 'base', template: { sel: '.danger', nth: 2 }, options: { region: { x: 300, y: 420, width: 960, height: 290 } } },
  { id: 'lab-admin-03', lane: 'found', caseTypes: ['crowded', 'region'], shot: 'base', template: { sel: '.danger', nth: 2 }, target: { sel: '.danger', nth: 3 }, regionAround: 30 },
  // ---- photo: Apollo 13 crew (held-out) ----
  { id: 'photo-apollo13-01', lane: 'found', caseTypes: ['photo-detail', 'face'], shot: 'base', template: { rect: D.mattingly } },
  { id: 'photo-apollo13-02', lane: 'found', caseTypes: ['photo-detail', 'face', 'scale'], shot: 's110', template: { rect: D.haise }, options: { scales: [1.0, 1.1] } },
  { id: 'photo-apollo13-03', lane: 'found', caseTypes: ['photo-detail', 'face', 'scale'], shot: 's90', template: { rect: D.lovell }, options: { scales: [0.9, 1.0] } },
  { id: 'photo-apollo13-04', lane: 'ambiguous', caseTypes: ['photo-detail', 'face'], shot: 'twin', template: { rect: D.mattingly, variant: 'twin' } },
  { id: 'photo-apollo13-05', lane: 'absent', caseTypes: ['photo-detail', 'face'], shot: 'base', template: { scenario: 'photo-bruegel-proverbs', rect: D.riverGirl } },
  // ---- photo: USGS Tesla quadrangle (held-out) ----
  { id: 'photo-usgs-tesla-01', lane: 'found', caseTypes: ['photo-detail', 'map-icon'], shot: 'base', template: { rect: D.livermore } },
  { id: 'photo-usgs-tesla-02', lane: 'found', caseTypes: ['photo-detail', 'map-icon', 'scale'], shot: 's110', template: { rect: D.junction }, options: { scales: [1.0, 1.1] } },
  { id: 'photo-usgs-tesla-03', lane: 'ambiguous', caseTypes: ['photo-detail', 'map-icon'], shot: 'twin', template: { rect: D.junction, variant: 'twin' } },
  { id: 'photo-usgs-tesla-04', lane: 'absent', caseTypes: ['photo-detail'], shot: 'base', template: { scenario: 'photo-iss-night', rect: D.cityLights } },
  // ---- photo: Bruegel, Dutch Proverbs (held-out) ----
  { id: 'photo-bruegel-proverbs-01', lane: 'found', caseTypes: ['photo-detail', 'crowded'], shot: 'base', template: { rect: D.pavilion } },
  { id: 'photo-bruegel-proverbs-02', lane: 'found', caseTypes: ['photo-detail', 'scale'], shot: 's110', template: { rect: D.riverGirl }, options: { scales: [1.0, 1.1] } },
  { id: 'photo-bruegel-proverbs-03', lane: 'ambiguous', caseTypes: ['photo-detail', 'crowded'], shot: 'twin', template: { rect: D.pavilion, variant: 'twin' } },
  { id: 'photo-bruegel-proverbs-04', lane: 'found', caseTypes: ['photo-detail', 'region'], shot: 'twin', template: { rect: D.pavilion, variant: 'twin' }, target: { img: 'b' }, regionAround: 60 },
  { id: 'photo-bruegel-proverbs-05', lane: 'absent', caseTypes: ['photo-detail'], shot: 'base', template: { scenario: 'photo-apollo13', rect: D.lovell } },
  // ---- photo: ISS night view (held-out) ----
  { id: 'photo-iss-night-01', lane: 'found', caseTypes: ['photo-detail'], shot: 'base', template: { rect: D.cityLights } },
  { id: 'photo-iss-night-02', lane: 'found', caseTypes: ['photo-detail', 'scale'], shot: 's110', template: { rect: D.orangePanel }, options: { scales: [1.0, 1.1] } },
  { id: 'photo-iss-night-03', lane: 'ambiguous', caseTypes: ['photo-detail'], shot: 'twin', template: { rect: D.cityLights, variant: 'twin' } },
  { id: 'photo-iss-night-04', lane: 'absent', caseTypes: ['photo-detail'], shot: 'base', template: { scenario: 'photo-usgs-tesla', rect: D.livermore } },
];
