# Third-party asset credits

Every asset in this folder is **CC0 1.0 Universal (public domain)** — https://creativecommons.org/publicdomain/zero/1.0/ .
No attribution is legally required; we credit the creators anyway. Raw downloads were deleted to save space after copying (re-download from the source URLs below if needed); only the Quaternius zips are kept in `Reference/ThirdPartyRaw/Quaternius/`.

Total size inside `Assets/_Project/ThirdParty`: **792 MB**.

Normal maps: Poly Haven `*_nor_gl_*` and ambientCG `*_NormalGL*` are **OpenGL convention (Y+)**, which is what Unity expects — set the texture type to *Normal map*, no green-channel flip needed. Poly Haven `*_arm_*` maps pack AO (R), Roughness (G), Metallic (B). Roughness maps must be inverted to use as URP Smoothness.

## Poly Haven — PBR textures (2K JPG)

Source: https://polyhaven.com (licence CC0). Location: `Assets/_Project/ThirdParty/PolyHaven/Textures/<id>/`. Maps: diff (albedo), nor_gl (normal, OpenGL), rough, ao where available.

| Asset | Author(s) | URL | Maps |
|---|---|---|---|
| Asphalt 02 | Rob Tuytel | https://polyhaven.com/a/asphalt_02 | ao, diff, nor_gl, rough |
| Asphalt 04 | Jenelle van Heerden, Sergej Majboroda | https://polyhaven.com/a/asphalt_04 | ao, diff, nor_gl, rough |
| Clay Roof Tiles | Amal Kumar | https://polyhaven.com/a/clay_roof_tiles | ao, diff, nor_gl, rough |
| Cobblestone Floor 08 | Rob Tuytel | https://polyhaven.com/a/cobblestone_floor_08 | ao, diff, nor_gl, rough |
| Concrete Floor Worn 001 | Dimitrios Savva, Rico Cilliers | https://polyhaven.com/a/concrete_floor_worn_001 | ao, diff, nor_gl, rough |
| Dirt | Charlotte Baglioni | https://polyhaven.com/a/dirt | ao, diff, nor_gl, rough |
| Dry Ground 01 | Rob Tuytel | https://polyhaven.com/a/dry_ground_01 | ao, diff, nor_gl, rough |
| Marble 01 | Rob Tuytel | https://polyhaven.com/a/marble_01 | ao, diff, nor_gl, rough |
| Old Planks 02 | Rob Tuytel | https://polyhaven.com/a/old_planks_02 | ao, diff, nor_gl, rough |
| Old Sandstone 02 | Dimitrios Savva | https://polyhaven.com/a/old_sandstone_02 | ao, diff, nor_gl, rough |
| Painted Metal Shutter | Dario Barresi, Rico Cilliers, Charlotte Baglioni | https://polyhaven.com/a/painted_metal_shutter | ao, diff, nor_gl, rough |
| Painted Plaster Wall | Amal Kumar | https://polyhaven.com/a/painted_plaster_wall | ao, diff, nor_gl, rough |
| Patterned Clay Plaster | Amal Kumar | https://polyhaven.com/a/patterned_clay_plaster | ao, diff, nor_gl, rough |
| Patterned Cobblestone | Rob Tuytel | https://polyhaven.com/a/patterned_cobblestone | ao, diff, nor_gl, rough |
| Patterned Concrete Pavers | Amal Kumar | https://polyhaven.com/a/patterned_concrete_pavers | ao, diff, nor_gl, rough |
| Random Bricks Thick | Rob Tuytel | https://polyhaven.com/a/random_bricks_thick | ao, diff, nor_gl, rough |
| Red Bricks 04 | Rob Tuytel | https://polyhaven.com/a/red_bricks_04 | ao, diff, nor_gl, rough |
| Rough Plaster Brick | Rob Tuytel | https://polyhaven.com/a/rough_plaster_brick | ao, diff, nor_gl, rough |
| Rusty Metal 02 | Rob Tuytel | https://polyhaven.com/a/rusty_metal_02 | ao, diff, nor_gl, rough |
| Sand 01 | Rob Tuytel | https://polyhaven.com/a/sand_01 | ao, diff, nor_gl, rough |
| Sandstone Blocks 08 | Rob Tuytel | https://polyhaven.com/a/sandstone_blocks_08 | ao, diff, nor_gl, rough |
| Sandstone Cracks | Rob Tuytel | https://polyhaven.com/a/sandstone_cracks | ao, diff, nor_gl, rough |
| Sandy Gravel 02 | Dario Barresi | https://polyhaven.com/a/sandy_gravel_02 | ao, diff, nor_gl, rough |
| Stone Tiles 02 | Charlotte Baglioni | https://polyhaven.com/a/stone_tiles_02 | ao, diff, nor_gl, rough |
| Terracotta Floor Tiles | Dimitrios Savva | https://polyhaven.com/a/terracotta_floor_tiles | ao, diff, nor_gl, rough |
| Weathered Brown Planks | Dimitrios Savva, Rico Cilliers | https://polyhaven.com/a/weathered_brown_planks | ao, diff, nor_gl, rough |
| White Rough Plaster | Rob Tuytel | https://polyhaven.com/a/white_rough_plaster | ao, diff, nor_gl, rough |
| Worn Plaster Wall | Dimitrios Savva | https://polyhaven.com/a/worn_plaster_wall | ao, diff, nor_gl, rough |
| Yellow Plaster | Rob Tuytel | https://polyhaven.com/a/yellow_plaster | ao, diff, nor_gl, rough |

## Poly Haven — HDRI skies (2K .hdr)

Location: `Assets/_Project/ThirdParty/PolyHaven/HDRIs/`. Licence CC0.

| HDRI | Author(s) | URL | File |
|---|---|---|---|
| Belfast Sunset (Pure Sky) | Greg Zaal, Dimitrios Savva, Jarod Guest | https://polyhaven.com/a/belfast_sunset_puresky | belfast_sunset_puresky_2k.hdr |
| Cobblestone Street Night | Greg Zaal, Jenelle van Heerden | https://polyhaven.com/a/cobblestone_street_night | cobblestone_street_night_2k.hdr |
| Goegap | Greg Zaal | https://polyhaven.com/a/goegap | goegap_2k.hdr |
| Kloofendal 43d Clear (Pure Sky) | Greg Zaal | https://polyhaven.com/a/kloofendal_43d_clear_puresky | kloofendal_43d_clear_puresky_2k.hdr |
| Kloofendal 48d Partly Cloudy (Pure Sky) | Greg Zaal, Jarod Guest | https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky | kloofendal_48d_partly_cloudy_puresky_2k.hdr |
| Kloppenheim 02 (Pure Sky) | Greg Zaal, Jarod Guest | https://polyhaven.com/a/kloppenheim_02_puresky | kloppenheim_02_puresky_2k.hdr |
| Kloppenheim 07 (Pure Sky) | Greg Zaal, Jarod Guest | https://polyhaven.com/a/kloppenheim_07_puresky | kloppenheim_07_puresky_2k.hdr |
| Qwantani Dusk 2 (Pure Sky) | Greg Zaal, Jarod Guest | https://polyhaven.com/a/qwantani_dusk_2_puresky | qwantani_dusk_2_puresky_2k.hdr |
| Qwantani Night (Pure Sky) | Greg Zaal, Jarod Guest | https://polyhaven.com/a/qwantani_night_puresky | qwantani_night_puresky_2k.hdr |
| Qwantani Sunset (Pure Sky) | Greg Zaal, Jarod Guest | https://polyhaven.com/a/qwantani_sunset_puresky | qwantani_sunset_puresky_2k.hdr |
| Syferfontein 1d Clear (Pure Sky) | Greg Zaal, Jarod Guest | https://polyhaven.com/a/syferfontein_1d_clear_puresky | syferfontein_1d_clear_puresky_2k.hdr |

## Poly Haven — 3D models (FBX, 1K textures)

Location: `Assets/_Project/ThirdParty/PolyHaven/Models/<id>/` (`<id>_1k.fbx` + `textures/` exactly as referenced by the FBX). Licence CC0.

| Model | Author(s) | URL |
|---|---|---|
| Barrel_01 | Jorge Camacho | https://polyhaven.com/a/Barrel_01 |
| Lantern 01 | Rajil Jose Macatangay | https://polyhaven.com/a/Lantern_01 |
| Ottoman 01 | Caspian Fortune | https://polyhaven.com/a/Ottoman_01 |
| Antique Ceramic Vase 01 | James Ray Cock | https://polyhaven.com/a/antique_ceramic_vase_01 |
| Bananas | Alexander Shulha | https://polyhaven.com/a/bananas |
| Brass Diya Lantern | Bhargav Kubal | https://polyhaven.com/a/brass_diya_lantern |
| Brass Goblets | Tina | https://polyhaven.com/a/brass_goblets |
| Brass Pan 01 | Rico Cilliers | https://polyhaven.com/a/brass_pan_01 |
| Brass Pot 01 | Rico Cilliers | https://polyhaven.com/a/brass_pot_01 |
| Brass Pot 02 | Rico Cilliers | https://polyhaven.com/a/brass_pot_02 |
| Brass Vase 01 | Rico Cilliers | https://polyhaven.com/a/brass_vase_01 |
| Brass Vase 02 | Rico Cilliers | https://polyhaven.com/a/brass_vase_02 |
| Brass Vase 03 | Rico Cilliers | https://polyhaven.com/a/brass_vase_03 |
| Brass Vase 04 | Rico Cilliers | https://polyhaven.com/a/brass_vase_04 |
| Cardboard Box 01 | Rahul Chaudhary | https://polyhaven.com/a/cardboard_box_01 |
| Carved Wooden Plate | Jan Martens | https://polyhaven.com/a/carved_wooden_plate |
| Ceramic Pot | Aron Łyczek | https://polyhaven.com/a/ceramic_pot |
| Ceramic Vase 01 | James Ray Cock | https://polyhaven.com/a/ceramic_vase_01 |
| Ceramic Vase 02 | James Ray Cock | https://polyhaven.com/a/ceramic_vase_02 |
| Ceramic Vase 03 | James Ray Cock | https://polyhaven.com/a/ceramic_vase_03 |
| Ceramic Vase 04 | James Ray Cock | https://polyhaven.com/a/ceramic_vase_04 |
| Concrete Road Barrier | Amal Kumar | https://polyhaven.com/a/concrete_road_barrier |
| Fire Hydrant | Gonçalo Felício | https://polyhaven.com/a/fire_hydrant |
| Folding Wooden Stool | Ulan Cabanilla | https://polyhaven.com/a/folding_wooden_stool |
| Food Apple 01 | Oliver Harries | https://polyhaven.com/a/food_apple_01 |
| Food Lime 01 | Oliver Harries | https://polyhaven.com/a/food_lime_01 |
| Food Pomegranate 01 | Oliver Harries | https://polyhaven.com/a/food_pomegranate_01 |
| Hand Truck | Mutanzom3D | https://polyhaven.com/a/hand_truck |
| Lantern Chandelier 01 | Kirill Sannikov | https://polyhaven.com/a/lantern_chandelier_01 |
| Lemon | Kuutti Siitonen | https://polyhaven.com/a/lemon |
| Metal Jug | Anzor Lezhava | https://polyhaven.com/a/metal_jug |
| Metal Trash Can | GurJas Studios | https://polyhaven.com/a/metal_trash_can |
| Painted Wooden Bench | Kirill Sannikov | https://polyhaven.com/a/painted_wooden_bench |
| Planter Pot Clay | Amal Kumar | https://polyhaven.com/a/planter_pot_clay |
| Plastic Crate 01 | PierreB3D | https://polyhaven.com/a/plastic_crate_01 |
| Plastic Crate 02 | Fabi_G | https://polyhaven.com/a/plastic_crate_02 |
| Plastic Monobloc Chair 01 | Kuutti Siitonen | https://polyhaven.com/a/plastic_monobloc_chair_01 |
| Pot Enamel 01 | Kuutti Siitonen | https://polyhaven.com/a/pot_enamel_01 |
| Potted Plant 02 | Rico Cilliers | https://polyhaven.com/a/potted_plant_02 |
| Potted Plant 04 | James Ray Cock | https://polyhaven.com/a/potted_plant_04 |
| Rollershutter Door | MP | https://polyhaven.com/a/rollershutter_door |
| Rollershutter Window 01 | MP | https://polyhaven.com/a/rollershutter_window_01 |
| Round Wooden Table 01 | Ulan Cabanilla | https://polyhaven.com/a/round_wooden_table_01 |
| Small Wooden Table 01 | Ulan Cabanilla | https://polyhaven.com/a/small_wooden_table_01 |
| Street Lamp 01 | Josh Dean | https://polyhaven.com/a/street_lamp_01 |
| Street Lamp 02 | Josh Dean | https://polyhaven.com/a/street_lamp_02 |
| Sweet Potato | Jan Martens | https://polyhaven.com/a/sweet_potato |
| Tea Set 01 | James Ray Cock, Rico Cilliers, Jurita Burger | https://polyhaven.com/a/tea_set_01 |
| Utility Box 01 | James Ray Cock | https://polyhaven.com/a/utility_box_01 |
| Vintage Oil Lamp | Monsta3D | https://polyhaven.com/a/vintage_oil_lamp |
| Water Manhole Cover | Raunox | https://polyhaven.com/a/water_manhole_cover |
| Wicker Basket 01 | Kuutti Siitonen | https://polyhaven.com/a/wicker_basket_01 |
| Wicker Basket 02 | Kuutti Siitonen | https://polyhaven.com/a/wicker_basket_02 |
| Wooden Barrels 01 | James Ray Cock | https://polyhaven.com/a/wooden_barrels_01 |
| Wooden Bowl 01 | Oliver Harries | https://polyhaven.com/a/wooden_bowl_01 |
| Wooden Bucket 01 | James Ray Cock | https://polyhaven.com/a/wooden_bucket_01 |
| Wooden Crate 01 | James Ray Cock | https://polyhaven.com/a/wooden_crate_01 |
| Wooden Crate 02 | James Ray Cock, Jurita Burger | https://polyhaven.com/a/wooden_crate_02 |
| Wooden Display Shelves 01 | James Ray Cock | https://polyhaven.com/a/wooden_display_shelves_01 |
| Wooden Lantern 01 | James Ray Cock | https://polyhaven.com/a/wooden_lantern_01 |
| Wooden Stool 01 | Kuutti Siitonen | https://polyhaven.com/a/wooden_stool_01 |
| Yellow Onion | Kuutti Siitonen | https://polyhaven.com/a/yellow_onion |

## ambientCG — PBR materials (2K JPG)

Source: https://ambientcg.com (author: Lennart Demes / ambientCG, licence CC0). Location: `Assets/_Project/ThirdParty/ambientCG/Materials/<id>/`. Maps: Color, NormalGL (OpenGL), Roughness, Metalness/AmbientOcclusion where available.

| Material | URL | Maps |
|---|---|---|
| Carpet 015 | https://ambientcg.com/view?id=Carpet015 | AmbientOcclusion, Color, NormalGL, Roughness |
| Fabric 019 | https://ambientcg.com/view?id=Fabric019 | Color, NormalGL, Opacity, Roughness |
| Fabric 085 | https://ambientcg.com/view?id=Fabric085 | AmbientOcclusion, Color, NormalGL, Roughness |
| Metal 015 | https://ambientcg.com/view?id=Metal015 | Color, Metalness, NormalGL, Roughness |
| Metal 047 B | https://ambientcg.com/view?id=Metal047B | Color, Metalness, NormalGL, Roughness |
| Metal 048 C | https://ambientcg.com/view?id=Metal048C | Color, Metalness, NormalGL, Roughness |
| Painted Metal 006 | https://ambientcg.com/view?id=PaintedMetal006 | AmbientOcclusion, Color, Metalness, NormalGL, Roughness |
| Painted Plaster 016 | https://ambientcg.com/view?id=PaintedPlaster016 | AmbientOcclusion, Color, NormalGL, Roughness |
| Plaster 003 | https://ambientcg.com/view?id=Plaster003 | Color, NormalGL, Roughness |
| Tiles 143 | https://ambientcg.com/view?id=Tiles143 | Color, NormalGL, Roughness |
| Tiles 144 | https://ambientcg.com/view?id=Tiles144 | Color, NormalGL, Roughness |

## Kenney — low-poly kits (FBX)

Author: Kenney (www.kenney.nl), licence CC0. Location: `Assets/_Project/ThirdParty/Kenney/<Pack>/` (FBX files + `Textures/` colormap used by the FBX).

| Pack | URL | Models | Location |
|---|---|---|---|
| Animated Characters 1 | https://kenney.nl/assets/animated-characters-1 | 4 | `Kenney/AnimatedCharacters1/` |
| Car Kit | https://kenney.nl/assets/car-kit | 50 | `Kenney/CarKit/` |
| City Kit (Commercial) | https://kenney.nl/assets/city-kit-commercial | 41 | `Kenney/CityKitCommercial/` |
| City Kit (Roads) | https://kenney.nl/assets/city-kit-roads | 95 | `Kenney/CityKitRoads/` |
| City Kit (Suburban) | https://kenney.nl/assets/city-kit-suburban | 40 | `Kenney/CityKitSuburban/` |
| Fantasy Town Kit | https://kenney.nl/assets/fantasy-town-kit | 167 | `Kenney/FantasyTownKit/` |
| Food Kit | https://kenney.nl/assets/food-kit | 200 | `Kenney/FoodKit/` |
| Furniture Kit | https://kenney.nl/assets/furniture-kit | 140 | `Kenney/FurnitureKit/` |
| Mini Characters 1 | https://kenney.nl/assets/mini-characters-1 | 43 | `Kenney/MiniCharacters1/` |
| Mini Market | https://kenney.nl/assets/mini-market | 30 | `Kenney/MiniMarket/` |
| Nature Kit | https://kenney.nl/assets/nature-kit | 329 | `Kenney/NatureKit/` |
| Survival Kit | https://kenney.nl/assets/survival-kit | 80 | `Kenney/SurvivalKit/` |

Notes:
- Kenney Animated Characters 1: `Model/characterMedium.fbx` (rigged), `Animations/idle|jump|run.fbx`, `Skins/*.png` (apply a skin as the albedo texture).
- Kenney Furniture Kit and Nature Kit FBX use material colours (no texture files). Nature Kit includes palm trees (`tree_palm*.fbx`); Fantasy Town Kit includes market stalls, carts, banners, lanterns (`stall*.fbx`, `cart*.fbx`).
- Quaternius packs were not included: their downloads are hosted in Google Drive folders (no direct file link), so they did not meet the "direct, no-login download" rule.

## Quaternius — Ultimate Modular Men (Feb 2022)
- Source: https://quaternius.com/packs/ultimatemodularcharacters.html (Google Drive download by the user)
- Author: Quaternius — Licence: CC0 1.0 (public domain)
- `Quaternius/UltimateModularMen/Animated/` — 11 individual characters with their own rig **and animations** (Adventurer, Beach, Casual_2, Casual_Hoodie, Farmer, King, Punk, Spacesuit, Suit, Swat, Worker). Good placeholders for Zain and male NPCs (Casual_Hoodie, Worker, Suit, Farmer).
- `Quaternius/UltimateModularMen/HumanoidRig/` — the same 11 characters on a Unity **Humanoid** rig without animations, for retargeting Mixamo animations. Set Rig → Animation Type = Humanoid in the import settings.
- Raw download (incl. .blend and glTF versions): `Reference/ThirdPartyRaw/Quaternius/UltimateModularMen/`

## Quaternius — Ultimate Modular Women
- Source: https://quaternius.com/packs/ultimatemodularwomen.html (Google Drive download by the user)
- Author: Quaternius — Licence: CC0 1.0 (public domain)
- `Quaternius/UltimateModularWomen/Animated/` — 10 individual characters with rig **and animations** (Adventurer, Casual, Formal, Medieval, Punk, SciFi, Soldier, Suit, Witch, Worker). Good placeholders for Nour (Casual, Formal) and female NPCs.
- `Quaternius/UltimateModularWomen/HumanoidRig/` — the same characters on a Unity **Humanoid** rig (plus a bare "Humanoid Rig"), for Mixamo animations.
- Raw download: `Reference/ThirdPartyRaw/Quaternius/UltimateModularWomen/`
