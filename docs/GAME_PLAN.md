# Heroes of Egypt — أبطال مصر
### Final Game Plan (v1.1 — 27 Nov 2026) · College project

> An open-world action-adventure set on a real-scale map of Egypt, where two young heroes — **Zain** and **Nour** — play together to rescue people from disasters, help the police catch criminals, and protect Egypt's heritage. Same freedom and excitement as big open-world games, **zero crime for the player**: every mission makes the city better.

**Current status:** this is a **college project**, not a published game. The college build (section 0) is what gets built and presented. Sections 1–10 describe the **full vision**: use them for the project report and presentation, and as the roadmap if the game is ever published later.

---

## 0. The college build — what to actually make

A complete open-world Egypt is a multi-year studio project. For college, build **one small district that feels alive and complete**, and show the bigger vision in the report and presentation.

### Scope: "Ramadan Nights in Islamic Cairo"
| Area | In the college build |
|---|---|
| **Map** | One district: **El-Moez Street → Al-Hussein → Bab Zuweila**, built from the real OpenStreetMap street layout, plus **Zain's home street in Downtown (وسط البلد)** and the drive between them along Al-Azhar Street (about 2 km: the Iftar Rush route). Cesium shows real Egypt around it (fly out to see the Nile and Pyramids at the start: a great "wow" moment for the presentation). |
| **Heroes** | Zain and Nour fully playable, **2-player split-screen** (2 gamepads, or keyboard + gamepad). |
| **Season** | Ramadan night: lanterns, khayamiya fabric, string lights, the Iftar cannon moment when the streets go quiet, crowds after Iftar. |
| **SUTech (the twist)** | Zain studies **Cybersecurity** and Nour studies **Computer Science & AI** there. A small piece of campus for the **Orientation Day tutorial** at the start and/or the **Graduation Project** finale, where AI professors question the heroes, right before your own real presentation. |
| **Street life** | Real brands and shops on the streets, and the **ful & ta'ameya cart** near Zain's home (busy at suhoor in Ramadan). Optional: a short Friday scene with empty streets and closed shutters after the Gomaa prayer. |
| **Missions (4 + 1)** | 0. **Decorate the Hara** (opening: help the kids hang garlands and lights in the alley) · 1. **Iftar Rush** (driving + traffic lights co-op) · 2. **Pickpocket in the crowd** (chase, the police NPC makes the arrest) · 3. **Lantern Workshop** (crafting mini-game) · 4. **The family Iftar table** (story ending scene at Zain's home). |
| **AI** | One AI feature done well: **talking NPCs** (e.g. the lantern maker and the witness in the pickpocket mission) in Egyptian Arabic or English. Add a simple AI Director spawning small events if time allows. |
| **Music** | The classic Ramadan songs as background music, and the **"Hena Masr" song from Banque Misr's 2026 campaign** as the main theme for the intro and trailer (see 5.5). |
| **Bridges & monorail** | The **6th of October Bridge** section over Downtown, as an elevated drive from Zain's home (built with Splines). Optional "wow" extra: a short **monorail ride** scene (one station + one stretch of elevated track) and the **Tahya Misr Bridge** in the opening flight. |
| **Madinaty (optional 5th mission)** | If time allows: a small piece of Madinaty with **Speaker Wars**. It's the best showcase of the AI dialogue (talking Gen Z boys down in real slang), so it works great in the presentation even as a small scene. |
| **Nour's home (optional, small)** | One scene only: Nour's balcony over the Alexandria Corniche at sunset, as the opening scene (she gets the call to come to Cairo) or a video call with Zain's family at Iftar. A balcony, the sea, the Corniche road and lights: little work, big emotional effect. |
| **Not in the college build** | Other cities, online co-op, ML-Agents training, Eid chapter, customisation shop. These stay in the "future work" part of the report. |

### Suggested timeline (adjust to your deadline)
| Weeks | Work |
|---|---|
| 1–2 | Unity setup, Cesium, import OSM streets of El-Moez into Blender → Unity, Starter Assets third-person controller |
| 3–5 | Zain & Nour characters (Mixamo), split-screen, a car, Nour's drone |
| 6–8 | Ramadan decorations, lighting, crowds, Iftar cannon moment, music |
| 9–11 | The 4 missions + AI NPC dialogue |
| 12–13 | Polish, bug fixing, record a gameplay video, write the report |
| 14 | Presentation |

### Tips for the grade
- **Show the "why":** a game that keeps the fun of open-world games but replaces crime with rescue and community, made for Egyptian families. That idea is the strongest part of the project.
- **Demo order:** start in space with Cesium while "Hena Masr" starts playing → zoom into Egypt → Nour on her Corniche balcony → zoom into Cairo → land on El-Moez at sunset → cannon fires → street goes quiet → lanterns glow → 2-player mission. Practise it so it runs smoothly on the presentation PC.
- **Record a backup video** in case the live demo has problems on the day.
- In the report, list every asset, plugin and song you used, with its source and creator: examiners like seeing proper credits.

### Naming
Use **Heroes of Egypt / أبطال مصر** (or *Masr Rescue*, *Nile Guardians*, *Cairo Heroes*) on the title screen and slides rather than "GTA": it shows the game is your own idea, and it avoids Rockstar's trademark if the project is ever shown online or published.

---

## 1. Vision and pillars

| Pillar | What it means in the game |
|---|---|
| **Real Egypt** | Real streets, real landmarks, real geography — Cairo, Giza, Alexandria, Luxor, Aswan, Sinai, Red Sea, Siwa. Real sounds: microbus calls, Adhan (respectfully, at real prayer times), street vendors, Nile boats. |
| **Heroes, not criminals** | The player never steals, never kills, never hurts civilians. Action comes from chases, rescues, races against time, driving, parkour, drones and teamwork. |
| **Play together** | 2 players at the same time (split-screen on one PC, online co-op later). Zain and Nour have different skills, so missions need both. |
| **AI-driven world** | NPCs you can actually talk to in Egyptian Arabic or English, an AI "Director" that creates new emergencies every session, AI-trained thieves and Cairo-style traffic. |
| **Proud and educational** | Every region teaches real history, culture and safety skills (first aid, flood safety, fire safety) without feeling like school. |
| **The warmth of Egyptian life** | Ramadan nights, Eid mornings, family gatherings, neighbours sharing food. The city changes with the seasons, and family is the place the heroes always come back to (see section 5). |

Target rating: **PEGI 12 / ESRB T** (action, no gore, no crime by the player). Family friendly and acceptable for Egyptian release.

---

## 2. The two heroes

Both are fully playable. In single-player you control one and the AI controls the other as your partner (switch any time with one button).

### Zain — زين (boy, 19)
- **Cybersecurity student at SUTech**, from **Downtown Cairo (وسط البلد)**. Outside class he volunteers with Civil Defence as a trainee paramedic: brains on the keyboard, action on the street.
- **Skills:** fast driving (ambulance, fire truck, motorbike), parkour across rooftops, carrying injured people, firefighting hose, swimming rescues in the Nile.
- **Cyber skills:** traces scam calls and fake websites, spots phishing messages, recovers hacked CCTV and accounts, and protects the heroes' systems when criminals try to hack them. Always on the right side: he works with the police's cybercrime unit and the owners of the systems.
- **Gadget:** rescue kit — stretcher, fire extinguisher, rope.

### Nour — نور (girl, 19)
- **Computer Science & Artificial Intelligence student at SUTech**, from **Alexandria, living near the Corniche (الكورنيش)**. During term she lives in student housing and goes home to Alexandria on holidays. Drone pilot and tech genius: she first learned to fly drones over the sea from her balcony.
- **How they met:** Zain (Cybersecurity) and Nour (Computer Science & AI) were put in the same team for a first-year project at SUTech that mixed students from both programmes. They've been best friends and partners ever since.
- **Skills:** flies a rescue drone (scouts, drops supplies, tracks thieves, thermal camera to find people under rubble), hacks traffic lights to open a path for the ambulance, first aid, structural scanning of damaged buildings.
- **Gadget:** tablet + drone, later upgraded with a net launcher to stop fleeing thieves non-violently.

### How Egyptians really dress (rule for every character and NPC)
- **Men in the city:** mostly everyday clothes: shirt or T-shirt, trousers or jeans, a jacket in winter; football jerseys on young men.
- **The galabeya (جلابية):** a long simple robe, plain or striped (white, grey, beige, brown, blue), worn by older men, workers, shop owners and village men, and by many men on Fridays and holidays. Usually **nothing on the head**, or a simple **flat cap** or **white skullcap (ta'iya)**: optional, never essential.
- **Never** the Gulf-style headscarf (shemagh/ghutra with the black band): Egyptian men don't wear it, and it would immediately look wrong.
- **Upper Egypt / Nubia:** some older men wear a white galabeya with a wrapped white **'emma** (turban), mostly in villages and on special occasions, not everyone.
- **Women:** a mix of headscarf (hijab) with modern clothes, colourful abayas, and women without headscarves, especially in Downtown, Alexandria and universities. Older women in popular areas often wear a long black galabeya and headscarf.
- **Kids:** T-shirts, tracksuits, football shirts; new clothes on Eid.

### Customisation
Modern Egyptian street style (clothes, hijab options for Nour, jerseys of the national team, galabeya for village missions, Civil-Defence uniforms). Unlockable through mission reputation, never paid with real money in the base game.

### Co-op combos (examples)
- Nour's drone finds a trapped family with thermal → Zain climbs in and carries them out.
- Zain drives the ambulance → Nour turns traffic lights green ahead of him.
- Thief runs into Khan el-Khalili → Nour tracks from the air, Zain chases on foot, police NPCs make the arrest when you corner him.

---

## 3. The map — real Egypt, built in phases

You cannot hand-build all of Egypt at full detail. The method is: **real geography everywhere, hand-crafted detail where players spend time.**

### How the real map is built
1. **Cesium for Unity** (installed) streams the whole real globe: real terrain height (Cesium World Terrain), satellite imagery, and OpenStreetMap buildings. This gives the true shape of Egypt instantly — the Nile, the Delta, the deserts, the Red Sea coast.
2. **OpenStreetMap data → Blender → Unity** for playable districts: real street layout, building footprints and heights are imported into Blender (with the free *Blosm* add-on), cleaned up, given Egyptian-style facades, then exported to Unity with collisions, so cars and players can use them.
3. **Hand-made hero landmarks**: Pyramids & Sphinx, Egyptian Museum / Grand Egyptian Museum, Cairo Tower, Al-Azhar, Khan el-Khalili, Citadel of Saladin, Qaitbay Citadel, Bibliotheca Alexandrina, Karnak, Abu Simbel, etc., modelled with ProBuilder/Blender from photo references.
4. **Google Photorealistic 3D Tiles** (through Cesium) look amazing for prototypes and trailers, but **check Google's Map Tiles API terms before using them in the shipped game** — they limit offline caching and some uses. Plan the final game around your own OSM-based meshes so you own the result.

### Map phases
| Phase | Area | Why |
|---|---|---|
| 1 — Prototype | **Downtown Cairo**: Tahrir, Egyptian Museum, Corniche, Zamalek, Qasr El Nil bridge | Dense streets, traffic, Nile — perfect test of everything |
| 2 — Vertical slice | + **Giza** (Pyramids, Grand Egyptian Museum) + **Islamic Cairo** (Khan el-Khalili, Al-Azhar, Citadel) | The "wow" postcard area for the trailer |
| 3 | **Alexandria** (Corniche, Qaitbay, Library) + Cairo–Alex desert road | Sea, storms, highway driving |
| 4 | **Luxor & Aswan** + Nile cruise route | The most colourful region: Nubian villages and island guesthouses, the Nile kids, feluccas, temples, balloons over Luxor |
| 5 | **Sinai & Red Sea** (Sharm El Sheikh, Dahab, Hurghada, St Catherine) | Diving, mountains, desert rescue |
| 2½ | **New Cairo & Madinaty** + the monorail East line | Modern Cairo, weekend missions with the youth, flyovers |
| 6 | **Siwa, White Desert, Suez Canal, New Capital** | Desert exploration & late-game events |

Travel between cities: drive, **real train lines** (Cairo–Alex–Luxor–Aswan), Nile boats, domestic flights as fast-travel.

### Modern Cairo: the monorail and the bridges
The game shows Egypt as it is **today**, not only its history. The new transport projects are a big part of what makes today's Cairo look different, and they make great gameplay.

**The Cairo Monorail (المونوريل)**
- **East line:** from the Nasr City / Cairo Stadium area out to the **New Administrative Capital**.
- **West line:** from Giza / the Nile side out to **6th of October City**.
- In the game:
  - **Ride it**: sit by the window and watch the city pass, or use it as **fast travel** between districts. Stations work as unlock points on the map.
  - **Elevated track** with its tall concrete pillars running above the highways: a landmark you can see from far away.
  - **Missions:**
    - "**Stuck Between Stations**": a power failure stops a train between stations; Nour's drone checks the track, and Zain helps the crew guide passengers along the emergency walkway.
    - A pickpocket chase that ends on a monorail platform.
    - A drone photo challenge flying alongside the train.
- Use the official route map and OpenStreetMap to place the exact stations and route.

**The bridges and flyovers (الكباري والمحاور)**
| Bridge / road | In the game |
|---|---|
| **6th of October Bridge** (كوبري أكتوبر) | The long elevated highway that crosses Downtown and the Nile. Close to Zain's home, it's the main driving route in Cairo and part of Iftar Rush. |
| **Tahya Misr Bridge** (كوبري تحيا مصر, on the Rod El-Farag Axis) | The very wide cable-stayed bridge over the Nile, a real record-breaker. A showpiece for the opening flight, sunset drives and drone stunts. |
| **Qasr El-Nil Bridge** | The classic bridge with the lion statues between Tahrir and Zamalek/Opera, for walking at night in Ramadan. |
| **The new axes and flyovers** (المحاور) | The many new flyovers and multi-level junctions across East Cairo (Heliopolis, Nasr City) and the Ring Road: high-speed chases and ambulance routes. |
| **Other Nile bridges** (15th of May, Imbaba, Abbas, University Bridge…) | Real crossings between districts, added as each area is built. |

- **Gameplay on bridges:** multi-level driving (a road above a road above a road), chase escapes using flyover exits, jams on bridges that the AI Director creates for ambulance missions, and night lighting views over the Nile.
- **How to build them:**
  - Roads and bridges are laid along curves with the **Splines** package (already installed). Use OpenStreetMap "bridge" and "layer" data to get the real path and height levels, then add pillars, railings and lights as prefabs.
  - Big landmarks (Tahya Misr's cables and towers, monorail stations) are modelled in **Blender** from photos.
  - The monorail train itself moves along a spline track (the Splines package's animate component).
  - AI traffic needs navigation links between the levels, so cars know which ramp goes up or down.

### SUTech — ElSewedy University of Technology: where the heroes study (the college twist)
Zain is a **Cybersecurity** student and Nour a **Computer Science & Artificial Intelligence** student at **ElSewedy University of Technology (SUTech, sut.edu.eg)**, Egypt's first polytechnic university. Its 4-year B.Tech is hands-on (about 60% practical, 40% theory), which fits two heroes who learn by building real things. The game is a college project about two college students, so the campus becomes part of the story. The final mission mirrors the real presentation of this game.

**The campus in the game (from the main-entrance photo)**
- **Buildings:** modern three-storey blocks in dark charcoal grey and light grey, with **turquoise/teal vertical stripes** and window frames.
- **Main entrance:** a big **angled facade** with a diagonal cut, the SUTech ElSewedy University sign on top, a glass entrance below, and "Polytechnic of Egypt" signage on the wall.
- **Outside:** black metal fence and gates, a wide **paved plaza** of light grey tiles with darker stripes, palm trees, green shrubs and red flower beds.
- **Banners:** tall colourful **banner flags** (purple, blue, red, pink) lining the walkway, with a clear blue sky above.
- **Colours for the UI of the university missions:** the university's purple and teal.
- Inside: labs, lecture halls, the library, the cafeteria, courtyards. Take your own photos on campus for these, and use the real location and layout from the map. The website photo is saved in `Reference/ElSewedyUniversity`.
- **Their programmes:** Nour's **Computer Science & AI** explains why she builds AI for her drone and understands the city's AI systems. Zain's **Cybersecurity** explains why he can stop hackers and scammers. Together they cover both sides: building smart systems and keeping them safe.
- Student life: classmates hanging out between lectures, the cafeteria queue, study groups on the stairs, posters for events and competitions.
- **Professors and classmates as AI-talking NPCs**: ask a professor about an assignment, joke with classmates, and they remember what the heroes did in the city ("I saw you on the news at the museum!").

**University missions**
| Mission | Gameplay |
|---|---|
| **Orientation Day** (tutorial) | The game's first mission: a first-year walk around campus that teaches the controls (walk, run, talk, use the phone, fly the drone) and the moment Zain and Nour are put in the same team. |
| **The Hackathon** | A 24-hour hackathon: build a **disaster alert app** for Egypt. Nour codes (a programming puzzle mini-game with code blocks), Zain tests it in the field around campus, and the app becomes a tool used later in the game. |
| **Building the Drone** | Robotics lab: Nour designs and builds her rescue drone (choose parts, balance weight vs. battery, test flights in the courtyard). It's the origin story of the drone used in every mission. |
| **Lab Overheat** | The server room in the CS building overheats with smoke during a late study night. Evacuate the lab, help a classmate who fainted, and save the team's project with a backup (a lesson about backups!). |
| **The Lost USB** | During exam week a classmate loses the only copy of their graduation project. Search the campus at night with clues, cameras and the drone. |
| **Ramadan Iftar on Campus** | The students' charity Iftar in the courtyard in Ramadan: set up tables, invite the security guards and cleaning staff, eat together. |
| **The Graduation Project** (finale) | Zain and Nour present their rescue system to a panel of professors. The professors are **AI NPCs who ask real questions** about the project, and the players answer. A meta wink: it mirrors the real presentation of this game. |

**Real location:** ElSewedy University of Technology, Plus Code 8G2H6PM4+7C (about **30.2332 N, 31.7061 E**), in the desert by the **Cairo–Ismailia road** toward 10th of Ramadan City, roughly **55 km north-east of Downtown**. In the game the campus is its own scene; getting there is part of student life: the morning **university bus or microbus** ride out of Cairo along the desert road (a driving mission option: "Late for the Exam", race the bus to the gate before the doors close).

**Permission:** the university's real name, campus and logo belong to SUTech. Ask your department or the university's media office before using them; for a student project they're likely to be supportive (and might even help with campus photos).

**In the college build:** add a small piece of campus for the **Orientation Day tutorial** at the start, and/or the **Graduation Project** scene at the end. The final scene works especially well in the presentation: show it right before you present for real.

### Islamic Cairo: Khan el-Khalili & the Citadel (showcase region, part of the college build)
Old Cairo at its most alive: narrow stone alleys, centuries-old mosques and gates, workshops where crafts are still made by hand, and the Citadel watching over it all from the hill.

**The look**
- **Khan el-Khalili (خان الخليلي):**
  - Narrow alleys under old stone arches and carved wooden mashrabiya windows.
  - Shops overflowing with brass lamps, coloured-glass lanterns, silver, perfume bottles, spices piled in pyramids, khayamiya fabric and papyrus.
  - The old cafés with big mirrors and brass trays, shisha smoke and mint tea, open until dawn.
  - Craftsmen hammering copper in Al-Nahhasin street.
- **Around it:** El-Moez Street, Al-Hussein Mosque and square, Al-Azhar Mosque, **Bab Zuweila** with its twin minarets, the Tentmakers' street (Al-Khayamiya), and Wekalet El-Ghouri.
- **The Citadel of Salah El-Din (قلعة صلاح الدين):** the massive walls on the Moqattam hill, the **Mosque of Muhammad Ali** with its silver domes and two tall pencil minarets, the alabaster courtyard and the famous clock tower, and the best view over Cairo: a thousand minarets, with the pyramids on the horizon on a clear day.

**Khan el-Khalili missions**
| Mission | Gameplay |
|---|---|
| **The Craftsman's Apprentice** | Old masters teach the heroes their crafts: engrave a brass plate, cut coloured glass for a lamp, stitch a khayamiya pattern. A workshop is about to close because young people don't learn the craft anymore; bring it customers and an apprentice to save it. |
| **Bread Bike Run** | Deliver bread on a bicycle with a big tray balanced on your head, through crowded alleys, without dropping a single loaf. A classic Cairo sight turned into a skill game. |
| **The Friendly Bargain** | A haggling mini-game: help a tourist pay a fair price, and help a shop owner who's having a bad day. Good bargaining = everyone leaves happy. |
| **Pickpockets of Khan el-Khalili** | The rooftop chase through the market (see the police missions). |
| **Fire in the Old Market** | A fire starts in a workshop deep in alleys too narrow for fire trucks. Evacuate the shops, carry the extinguishers in, and Nour's drone maps the spread from above. |
| **Tanoura Night** | Help the tanoura (Sufi whirling dance) troupe at Wekalet El-Ghouri get ready for the show: find a missing drummer, fix the lights, then watch the colourful skirts spin (a rhythm mini-game). |
| **The Mirror Café** | Find the old storyteller in the famous mirrored café; he gives hidden-history riddles that unlock secret spots in the old city. |

**Citadel missions**
| Mission | Gameplay |
|---|---|
| **Cannon Crew** | Help prepare the Ramadan Iftar cannon on time (see the Ramadan chapter). |
| **The Clock That Never Ticked** | The story of the French clock in the Muhammad Ali Mosque courtyard, given to Egypt in return for the Luxor obelisk now in Paris, and famous for not working well. Nour takes on a fun puzzle trying to understand its mechanism, while the player learns the history. |
| **The Walls of Salah El-Din** | A history trail along the walls and towers, with short stories about Salah El-Din and the Citadel's past, ending at sunset at the big viewpoint. |
| **A Thousand Minarets** | Drone photo challenge: capture the best shot of Cairo's minarets from the Citadel at sunset or under the full moon. |
| **The Medal** | Story reward: after the Pharaoh's Mask arc, the police honour Zain and Nour at a ceremony at the Citadel, with both families watching. |

**Respect rules:** inside mosques, players walk slowly, remove shoes at the entrance, and wear proper clothes (the game dresses the heroes automatically). No missions inside prayer halls during prayer times.

**In the college build:** Khan el-Khalili, El-Moez and Al-Hussein are already the main map. **Bread Bike Run** and **The Craftsman's Apprentice** (as the Lantern Workshop) fit straight in. The Citadel can appear as the skyline on the hill, with the Iftar cannon fired from it.

### Giza: the Pyramids & the Grand Egyptian Museum (showcase region)
The most famous view in the world, and the new **Grand Egyptian Museum (GEM, المتحف المصري الكبير)** right next to it. Together they show ancient and modern Egypt side by side: the perfect "postcard" area for the trailer.

**The look**
- **The Giza Plateau:** the three pyramids of **Khufu, Khafre and Menkaure**, the small queens' pyramids, the **Sphinx**, the Valley Temple, and the Panorama viewpoint over all nine pyramids with the desert behind and Cairo's buildings in front.
- **The Grand Egyptian Museum:** the huge triangular glass-and-stone facade facing the pyramids, the giant **statue of Ramses II** in the entrance hall, the **Grand Staircase** lined with pharaohs' statues and ending in a window with a direct view of the pyramids, the **Tutankhamun galleries** with his complete treasures, and **Khufu's solar boat**.
- **Light:** golden sunset on the stone, the pyramids lit up at night, and the museum's glass reflecting the plateau.

**Giza missions**
| Mission | Gameplay |
|---|---|
| **Opening Night at the GEM** | A huge celebration night at the museum. Guide crowds of visitors, help an elderly man up the Grand Staircase, and find a child who got lost between the statues. |
| **The Pharaoh's Mask** (main story) | A smuggling gang tries to steal a golden artefact from the GEM. Investigate CCTV, follow clues through the galleries, chase the van from Giza across the bridges, and stop it before the port. The police make the arrests. |
| **The Solar Boat** | Help the museum's restorers: a puzzle mini-game rebuilding a model of Khufu's boat plank by plank, while learning how it was built 4,500 years ago. |
| **Night of the Drones** | Nour programs a **drone light show** over the pyramids for a national celebration: design shapes in the sky (an ankh, the Egyptian flag, Zain's face as a joke). |
| **Khamsin at the Plateau** | A sudden sandstorm hits the plateau full of tourists. Get everyone to shelter in the museum and the visitor centre, with zero visibility. |
| **Camel & Horse Care** | Bring water and shade, call the vet for a tired horse, and report owners who treat animals badly. Kind treatment of animals is rewarded across the game. |
| **The Sphinx's Riddle** | A trail of history riddles around the plateau (written by the AI), ending at the Panorama at sunset. |
| **Tourist Helper** | Help lost tourists, translate for them, and protect them from fake guides and scams (links to the "Tourist Scam Ring" police mission). |

**Respect rules built into the game**
- Players **can't climb the pyramids** or damage anything: the game teaches that the monuments are protected.
- Inside the museum, players walk (no running or vehicles) and can read a short description card for every major object, in Arabic and English.

**How to build it**
- The pyramids and the Sphinx are simple big shapes; the realism comes from good stone textures, sand, and lighting. Cesium gives the real plateau terrain and position.
- The GEM interior is the most work: build the Grand Staircase, the entrance hall with Ramses II, and one Tutankhamun gallery first.
- Statues and artefacts can come from **3D scans** that museums and heritage projects publish online. Check each model's licence and credit it.

### Alexandria: Qaitbay Citadel & the Library (showcase region, Nour's home city)
Alexandria is Nour's city: the sea, the wind, the long Corniche, old elegant buildings, fishermen and the smell of grilled fish. It feels completely different from Cairo: open, breezy and blue.

**The look**
- **The Corniche:** the long seafront road curving around the Eastern Harbour, waves hitting the breakwater rocks, colourful fishing boats, the yellow **Raml tram**, the **Stanley Bridge** at sunset, and the old cafés facing the sea.
- **Qaitbay Citadel (قلعة قايتباي):** the 15th-century stone fortress at the tip of the harbour, built where the ancient **Pharos Lighthouse** (one of the Seven Wonders) once stood. Sea on three sides.
- **The Bibliotheca Alexandrina (مكتبة الإسكندرية):** the giant tilted disc of glass and aluminium facing the sea, the granite wall carved with letters from scripts all over the world, the huge terraced reading hall, the planetarium sphere, and the manuscripts museum.
- **More places:** Kom el-Dikka Roman theatre, Pompey's Pillar, the Catacombs, Montaza Palace gardens, the fish market and boatyards in Anfushi.
- **Weather:** sunny summers full of beach umbrellas, and dramatic **winter storms (النوات)**, which Alexandrians give names to, with waves crashing over the Corniche.

**Qaitbay missions**
| Mission | Gameplay |
|---|---|
| **The Sunken Lighthouse** | Dive in the Eastern Harbour with archaeologists to see the real **underwater ruins**: giant stone blocks and statues from the ancient Pharos and the royal quarter. Nour's waterproof drone lights the way; photograph the pieces for the scientists. |
| **Fishermen in the Storm** | A named winter storm hits while small fishing boats are still out. Guide them back into the harbour behind Qaitbay, and rescue a boat whose engine failed near the rocks. |
| **Keepers of the Fort** | A history trail through the citadel's towers and walls, ending on the roof at sunset with the whole Corniche lit up behind you. |
| **Fishing with Dad** | A calm family mission: early-morning fishing with Nour's dad from the breakwater, then cooking the catch at his restaurant. |

**Library missions**
| Mission | Gameplay |
|---|---|
| **The Lost Manuscript** | An old manuscript is missing from the manuscripts museum. Was it stolen or just misplaced? Investigate with the **AI librarian** (talking NPC), follow catalogue clues through the terraced reading hall, and find it before an international exhibition. |
| **Science Night** | Nour's big moment: help her team build a rescue robot for a youth science competition at the library, then present it under the planetarium dome. |
| **The Library of the Ancients** | A short animated story about the ancient Library of Alexandria, then a quiz trail through the modern building's exhibits. |
| **Study Group** | Help stressed university students before exams: find quiet spots, return lost notes, calm a panicking student. (A wink at your own college project!) |

**Around the city**
- **Tram Dash:** race the Raml tram along the Corniche on a bike.
- **Sunset on Stanley Bridge:** photo spot and a meeting point for the two heroes.
- **Montaza picnic:** a family outing on Eid.

**How to build it:** the Corniche curve, harbour and breakwaters come from Cesium + OpenStreetMap. Qaitbay is a simple block fortress (great for ProBuilder). The library disc is one large curved shape with a pattern texture. The sea needs a good wave shader, with bigger waves for storm missions.

### Aswan & Nubia — the most colourful place in Egypt (showcase region)
Aswan is the region that should make players stop and just look. It's calm, warm and full of colour, with the friendliest people in the game. It's the opposite of busy Cairo.

**The look (art bible from reference photos)**
- **Houses painted in bright solid colours:** sky blue and turquoise above all, plus sunny yellow, orange, pink, green and white.
- **Nubian architecture:** white **domes** and long **barrel-vaulted roofs**, rows of **arched windows and doors**, thick rounded mud-brick walls with crenellated tops, wide terraces and stairs going down to the Nile.
- **Hand-painted decoration everywhere:**
  - **Patterns:** borders of triangles and zig-zags in red, yellow, blue and green; diamond-tiled stairs; stars, crescents, eyes and ankh symbols.
  - **Murals:** faces, camels, palms, fish and crocodiles.
  - **Doors:** framed with painted arches, and decorated plates hung on the walls.
- **Setting:**
  - Golden **sand dunes right behind the village** on the west bank.
  - Smooth dark **granite boulders** in the Nile.
  - Palm trees, white **feluccas** with tall sails, and colourful wooden motorboats.
- **Life on the streets:**
  - Sandy lanes with **souk stalls**: woven baskets hanging in rows, colourful scarves, rugs, spices, Nubian crafts.
  - Wooden benches with striped cushions, camels resting in front of blue houses.
  - Men mostly in white or light galabeyas (some older men with a wrapped white 'emma, many with nothing on the head), women in colourful dresses and headscarves.
- **Light:** strong sun, deep blue sky, and **golden sunsets** over the dunes and the Nile: the time to show everything.

**Places**
| Place | In the game |
|---|---|
| **The Nubian villages** (e.g. Gharb Soheil on the west bank) | The main showcase: walkable colourful lanes, guesthouses, souk, the famous houses with crocodiles. |
| **Elephantine Island & the islands in the middle of the Nile** | Nubian villages and **colourful guesthouses and hotels** on the islands, reached only by boat. Their own small world with no cars. |
| **Aswan Corniche** | Feluccas lined up, the city's colourful buildings along the river. |
| **Philae Temple, the Botanical Island, the Aga Khan Mausoleum, the Monastery of St Simeon** | Landmarks for exploration and photo challenges. |
| **Abu Simbel** (south) | The famous sun festival, when the sun lights up the inner sanctuary, as a special event. |

**People and characters**
- Nubians are known as the **kindest and most welcoming** people in Egypt, and the game should feel like that: hosts who invite you for tea and karkadeh (hibiscus), grandmothers who tell old Nubian stories, musicians playing the **tar drum** and the **oud**.
- **The Nile kids:** children paddling on **wooden boards and small home-made boats** with their hands, racing each other, laughing, singing to the passing feluccas and swimming happily in the Nile. They become the heroes' little friends and guides.
- **Faces and features must be designed carefully and beautifully:** real Nubian and Upper Egyptian features and darker skin tones, done with respect and never as a caricature. Use reference photos, ideally of real people who agree to be references, and ask Nubian students or community members to review the characters.
- A few **Nubian-language greetings** in the dialogue (with Arabic/English subtitles), and Nubian music in the soundtrack (credited).

**Aswan missions**
| Mission | Gameplay |
|---|---|
| **Board Boat Race** (سباق الألواح) | The Nile kids challenge Zain to their race on wooden boards, paddling with hands between the boulders. Fun, splashy, full of laughter. |
| **Paint the Guesthouse** | A Nubian family is getting their island guesthouse ready for the season. Help repaint the walls with Nubian patterns in a **painting mini-game**, where you choose colours and stamp triangles, stars and fish. Your design stays in the world. |
| **The Current** | One of the Nile kids' boards drifts toward a strong current near the rocks. Nour's drone drops a life ring, and Zain swims out. The kids learn a safety tip, then go back to playing happily. |
| **Felucca Delivery** | Sail a felucca between the islands delivering supplies to the guesthouses, using the wind: a calm, beautiful sailing mini-game. |
| **The Nubian Wedding** | The whole village celebrates a wedding at night: henna, music, dancing, lights on the water. Help prepare, then just enjoy it (a reward scene). |
| **Lost Tourist in the Dunes** | A tourist walks into the desert behind the village at noon; find them with the drone before heatstroke. |
| **Sun Festival at Abu Simbel** | Help organise the huge crowd and get everyone in safely to see the sun reach the statues. |

**Luxor — sunrise in a hot-air balloon (المناطيد)**
Luxor's balloons are one of the most beautiful sights in Egypt and a perfect "wow" moment for the game.
- **The scene:** before dawn, dozens of colourful balloons inflate with roaring flames on the West Bank, then rise together as the sun comes up. Below: the Nile, green fields and banana farms, the Valley of the Kings, Hatshepsut's temple, the Colossi of Memnon, and Karnak and Luxor Temple across the river. The sky fills with balloons in every colour.
- **Free ride:** take a balloon ride any morning as a peaceful sightseeing experience. Both players ride in the same basket, and the camera can be moved freely to look around and take photos.
- **Balloon missions:**

| Mission | Gameplay |
|---|---|
| **Balloon Pilot** | Learn to fly a balloon: only up and down (burner on or off), and find the wind layers at different heights to steer toward the landing field. Calm, skilful, beautiful. |
| **Sunrise Photographer** | Nour flies her drone among the balloons for perfect sunrise photos of balloons over the temples. |
| **Safe Landing** | The wind changes suddenly; guide your balloon and help the others land safely in the fields away from the river and power lines, while Zain coordinates the ground crews racing in pickup trucks. |
| **The Balloon Festival** | A special event with extra balloons in special shapes and colours, a race to touch target markers in the fields. |
| **Morning Over the Kings** | A story scene: Zain's Gedo or Nour's Teta finally rides a balloon for the first time, a gift from the heroes. |

- **How to build it:** a balloon is a simple model (envelope + basket + burner). Make one model with many colour/pattern variations (Egyptian patterns on some of them), floating with simple wind physics. Flame and light effects with particles. The sunrise is the most important shot: build a dedicated lighting setup for it.

**Also in Luxor**
- Karnak and Luxor Temple at night, the Valley of the Kings, horse carriages on the Corniche (treat the horses well: an animal-care side mission), and banana farms and villages on the West Bank.

**How to build it**
- Real island and river shapes from Cesium + OpenStreetMap; the villages are hand-built in **Blender/ProBuilder** from the reference photos (domes and vaults are simple shapes to model).
- Make a **Nubian pattern library**: a set of painted pattern textures (triangles, zig-zags, stars, fish, crocodiles, eyes) used as decals on the walls, so every house can look different without new models.
- A **water shader** for the Nile (clear, slightly green near the rocks) with splashes for the board boats and feluccas.
- Save the reference photos in `G:\GTA Egypt\Reference\Aswan_Nubia` (outside the Unity `Assets` folder, so they don't go into the game build). Use photos from the internet **only as reference** for modelling and colours. The textures in the game should be painted by the team or come from your own photos taken in Aswan.

### The city's rhythm: everyday and weekly life
The city follows a real Egyptian daily and weekly routine, so it feels lived-in, not like a theme park.

**Every morning: ful and ta'ameya for breakfast (فول وطعمية)**
- **Ful carts (عربية الفول)** appear on street corners every morning: the big copper pot (qidra) of slow-cooked ful, the seller ladling it with oil, cumin and lemon, ta'ameya frying in a huge pan, piles of fresh baladi bread, pickles, salad and eggs.
- People eat standing around the cart before work and school, or carry bags home for the family. Popular breakfast restaurants have crowds and queues.
- **In the game:**
  - Zain's morning starts at the ful cart near his building in Downtown, and the seller greets him by name. Nour's starts with ful and ta'ameya in Alexandria.
  - Eating breakfast gives the heroes an **energy boost** for the day.
  - **Breakfast Run:** bring ful, ta'ameya and bread home for the whole family while it's still hot, a small daily mission.
  - The carts disappear by late morning, and the same corners turn into other street stalls.

**Friday: the quiet day (يوم الجمعة)**
| Time | What players see |
|---|---|
| **Morning** | The quietest morning of the week. Families sleep in, and the **big Friday family breakfast** (ful, ta'ameya, eggs, cheese, baladi bread) happens at home, a family scene at Zain's or Nour's home. |
| **Before the prayer** | Men in clean clothes walk to the mosques, the Friday sermon (khutba) is heard from loudspeakers, and big mosques fill so much that people lay prayer mats on the pavement and the street outside. Traffic stops around the mosques. |
| **After the Gomaa prayer** | The streets become **empty and quiet**: almost no cars, people go home for the family lunch, and the city goes calm. |
| **All day** | **Most shops are closed**, with shutters down. Only some bakeries, pharmacies, cafés and restaurants stay open. Downtown and the markets look completely different from the weekdays. |
| **Evening** | Some life slowly comes back: families on the Nile Corniche, cafés filling up. Madinaty and the malls get busy with young people (see the Weekend in Madinaty missions). |

- **In the game:**
  - The **AI Director** and the NPC schedules follow the real day of the week. Friday has fewer cars, fewer NPCs and closed shops, so a Friday mission feels different (an Iftar Rush on a Friday is much faster).
  - Missions avoid the streets in front of mosques during the prayer. The game shows the scene with respect, and the heroes wait or help keep the road clear.
  - Some Friday-only content: the family breakfast and lunch, a peaceful Friday-afternoon walk or drive through empty Downtown, and the evening outing.

**Real brands and shops**
The game uses **real, well-known international and Egyptian brands** to make the streets feel authentic. Examples:
- **Food:** famous koshari, ful and ta'ameya places, Egyptian sweet shops and juice shops, local bakeries, plus international fast-food chains.
- **Shops:** supermarkets, mobile phone shops (the Egyptian mobile networks), pharmacies, fashion stores.
- **Everyday life:**
  - Real bank branches and ATMs, petrol stations, food-delivery and ride-hailing apps on Nour's phone.
  - Egyptian snacks and soft drinks in the kiosks, and real car brands and models (the Toyota microbuses, the classic taxis).
- **Placement:** put each brand where it really is. For example, the famous koshari and sweet shops of Downtown go in Downtown, and the Alexandria ful places go on the Alexandria streets.
- **For the college project:** fine to use them, and credit them in the report. If the game is ever published, each company's permission is needed. That could become a big advantage: Egyptian brands might want to **partner with or sponsor** the game.

### Coptic Cairo & the Church of the Virgin Mary in Zeitoun
Egypt's Christians are part of everyday Cairo, and the game shows that naturally, the same way it shows Ramadan.

**Places**
| Place | In the game |
|---|---|
| **Church of the Virgin Mary in Zeitoun** (كنيسة السيدة العذراء بالزيتون) | A major landmark in the Zeitoun district (north-east Cairo, near Heliopolis): the white church with its large central dome and smaller domes topped with crosses, the courtyard and the gates. A place of pilgrimage for Copts and visited by many Muslims too. Built by us in Blender from reference photos. |
| **Old Cairo / Coptic Cairo** | The Hanging Church (المعلقة), the Coptic Museum, Ben Ezra Synagogue and the Mosque of Amr ibn al-As side by side: the "religions complex" (مجمع الأديان). |
| **St Mark's Cathedral, Abbasiya** | The seat of the Coptic Pope; Christmas Eve mass. |

**Missions & moments (always respectful: worship itself is never a mini-game)**
| Mission | Gameplay |
|---|---|
| **Christmas Eve with Uncle Girgis** (7 January) | Help Uncle Girgis's family get to midnight mass on time through the busy streets, then the family visits for Christmas sweets (kahk is shared at both feasts!). Zain's family visits him, just as he joins their Iftar. |
| **Feast of the Virgin crowds** (August) | Thousands of visitors at Zeitoun during the Feast of the Virgin: guide lost elderly visitors, help an ambulance through the crowd, find a child separated from their family. |
| **Easter & Sham El-Nessim** | The morning after Coptic Easter the whole country picnics on Sham El-Nessim: feseekh, coloured eggs, parks and the Nile Corniche packed with families of every faith. |
| **Neighbours** | Muslim and Christian neighbours helping each other prepare for each other's feasts: lanterns for Ramadan, decorations for Christmas. |

**In the college build:** the Zeitoun church is outside the Downtown → Al-Hussein area, so it goes on the "future work" list, or can be shown on its own in the presentation once it's modelled.

### Sensitive areas
Leave out or keep generic: military zones, real police stations' interiors, borders, and anything restricted to photograph in Egypt.

---

## 4. Missions — good, exciting, never criminal

Instead of a "wanted level" the game has a **Hero Reputation (سمعة البطل)** meter and a **City Trust** meter per district. Doing missions raises them and unlocks gear, vehicles, clothes and new areas. Reckless driving lowers reputation; pedestrians always dodge (no running people over), and if something goes wrong an ambulance arrives — the player is never rewarded for harm.

### Mission levels — from easy to hard (the college build's 10 levels)
The story plays as **10 levels**. Each level adds something new to deal with: a timer, more stops, traffic, crowds,
weather, darkness, then flying. Every level gives **1–3 stars** (finish = 1 star; the 2nd and 3rd star for doing it well) and
shows your best time. Finished levels can be replayed from the **Missions** board (pause menu) to earn more stars. Failing is
never harsh: the level restarts from its start with a tip.

| # | Level | Where / when | What you do | New difficulty | ★★ / ★★★ |
|---|---|---|---|---|---|
| 1 | **Orientation Day** | SUTech, Oct 2026 | Learn to walk, run, jump, talk, sit; meet Nour and Dr. Mai | none: tutorial | under 5 / 3 min |
| 2 | **Decorate the Hara** | El-Moez, eve of Ramadan | Hold the ladders while the fawanees go up (co-op is faster) | gusts of wind blow a decoration down: hold it again | under 5 min / under 2:50 (by time until the gusts exist) |
| 3 | **Iftar Rush** | Al-Azhar St, 1 Ramadan | Deliver hot meals to 3 families before Maghrib | **timer** + **roadworks**: 2–3 barrier lines wall to wall force a detour (checked so every door stays reachable); the clock is tuned to the walk | ~7 min to spare / all meals hot |
| 4 | **The Pickpocket** | Al-Hussein, night | Witnesses, then chase the thief through the crowd | **crowd + carts** in the way; he gets away if nobody is within 45 m of him for 30 s | caught within 60 s / 40 s of him running |
| 5 | **Lantern Workshop** | Taht el-Rab' | Craft a fanous: shape, glass, solder joints | **precision** (faster marker each joint) | 1 miss / no misses |
| 6 | **Ambulance Shift** | Downtown, rain, 2 Ramadan afternoon | 3 ambulance calls back to back before the shift ends (12 min) | **rain** (wet roads, longer braking), **rush-hour traffic**, the shift clock | under 10:30 / 7:30 |
| 7 | **Family Iftar** | Zain's home, 2 Ramadan | Lantern for Salma, plate for Mona, dates to the table | **real deadline**: everything before the Adhan (it no longer waits), more jobs | table ready in 4 min / 2:30 |
| 8 | **Khamaseen Rescue** | Cairo–Ismailia road | From the Chillout station (km 3) take the Civil Defence van 3 km out to a broken-down microbus, help its 3 passengers aboard, drive them back within 9 min | **sandstorm** (~250 m visibility), stalled cars and lane closures on the road, **night** | under 8:00 / 5:30 |
| 9 | **Air Ambulance** (built) | Al-Hussein Hospital helipad → building site at the foot of the Moqattam (~1.3 km) | Fly the air ambulance to a worker who fell from the scaffolding, land inside the coned H, carry him aboard on the stretcher, land back on the hospital pad within 8 min | **flying**, **wind gusts** off the cliff (orange smoke + windsock show them), the tower crane, a **precise landing** | 2★ under 8 min, 3★ under 5 min |
| 10 | **Graduation Day** | SUTech, 2030 | Present the project to three examiners | the **hardest questions**, everything you learned | finishing = ★★★ |

Around the levels, the free-roam loop never stops: good deeds, hidden lanterns, the photo album, ambulance calls, and from
level 9 on the **helicopter** (helipads at the hospital, Downtown, SUTech and Cairo International Airport) for fast travel.

### A. Disaster response (main story)
Inspired by real risks in Egypt — fictionalised, respectful, and focused on rescue and preparedness.

| Mission | Location | Gameplay |
|---|---|---|
| **The Winter Storm** | Alexandria | Storm surge floods the Corniche. Rescue people from cars and ground floors by boat, Nour's drone delivers life jackets, clear drains before the second wave. |
| **Night of the Collapse** | Old Cairo | An old building collapses. Thermal drone search, careful rubble removal mini-game, first aid, guide the ambulance through narrow alleys. |
| **Flash Flood in the Valley** | Upper Egypt (Aswan/Sohag area) | Sudden desert flood hits villages. Evacuate families to high ground, rescue livestock, and handle the scorpion risk after the storm with medical deliveries. |
| **Khamsin** | Cairo–Alex desert road | Sandstorm, zero visibility, multi-car pile-up. Guide drivers out, mark the road for fire trucks. |
| **The Heatwave** | Cairo | Distribute water, help elderly people to cooling centres, spot heat-stroke symptoms. |
| **Fire in the Fields** | Nile Delta | Crop fire spreading to a village; firefighting truck + drone to map the fire line. |
| **Black Water** | Red Sea | Oil spill threatens coral reefs; boat cleanup, rescue sea turtles, diving section. |
| **The Tremor** | Greater Cairo | Earthquake event (inspired by the 1992 quake): school evacuation, find missing kids, check buildings with Nour's scanner. |
| **Derailed** | Upper Egypt rail line | Train accident response: triage, helicopter landing zone, keep crowds safe. |

### B. Helping the police (non-violent)
The player gathers evidence, chases, tracks and corners — **the police NPCs make every arrest.** No guns for the player.

| Mission | Gameplay |
|---|---|
| **The Pharaoh's Mask** | A smuggling gang tries to steal a golden artefact from the **Grand Egyptian Museum**. Investigate CCTV, chase the van across Cairo, recover it before it reaches the port. (Big story arc against antiquities trafficking; full details in the Giza section of the map chapter.) |
| **Pickpockets of Khan el-Khalili** | Spot the thief in the crowd (AI-driven behaviour), parkour chase across rooftops, drone net. |
| **Tourist Scam Ring** | Undercover: collect evidence of a fake tour company cheating tourists, help them get their money back. |
| **Lost Child at the Moulid** | Huge festival crowd; use clues and drone to reunite a child with family before dark. |
| **Motorbike Snatchers** | High-speed chase through traffic; Nour hacks lights to box them in for the police. |
| **Cyber Fraud** | Zain traces a phone scam targeting elderly people (a cyber-investigation mini-game: follow numbers, fake websites and transfers); Nour tracks the caller's location with the drone, and the police's cybercrime unit makes the arrest. |
| **The Hacked Cameras** | Part of the Pharaoh's Mask story: the gang hacks the museum's CCTV. Zain restores the cameras and finds how they got in, while Nour uses AI to match faces and cars in the footage. |

### C. Community & heritage (side missions)
- **Ramadan & Eid missions** — a full seasonal chapter of their own (section 5).
- **Medicine Run** — reach remote villages with medicines; desert driving.
- **Clean the Nile** — boat cleanup + recycling challenge.
- **Save the Tomb** — Saqqara/Luxor archaeology puzzles, stop looters (report them, help the Tourism & Antiquities Police).
- **Rebuild the School** — collect materials, coordinate volunteers.
- **Plant the Desert** — tree planting with the community in the New Capital green belt.

### D. Fun activities (free roam)
Microbus/taxi driver jobs, delivery jobs, felucca races on the Nile, desert rally, sandboarding in Siwa, Red Sea diving, street football tournaments, photography challenges at landmarks, food stalls (koshari, ta'ameya) that restore energy.

### E. Dynamic events (AI Director)
Every session the AI Director spawns new small emergencies near the players: car accident, kitchen fire, lost tourist, stuck elevator, purse snatching, drowning swimmer. So the world never feels empty.

**Built so far: the good-deeds loop (فعل الخير)** — runs alongside the story, wherever the heroes walk:
- **People who need a hand** appear 16–40 m away every half-minute or so, with a floating gold marker. Walk up and press Interact:
  carry Teta's heavy shopping to her doorman (quick = bonus), take a lost child back to their mother (they hold on to you;
  don't leave them behind), walk a visitor or a first-year student to a landmark and hear a **true fact** about it (Groppi 1925,
  Khan el-Khalili 1382, Al-Azhar 970…), grab a fruit seller's rolling oranges before the timer ends, and in Ramadan's last
  90 minutes before Maghrib hand out dates and water to passers-by. Ignored offers simply go away — nothing punishes.
- **Kindness streak**: help again within 3 minutes and the reputation multiplier climbs (x1.25 … x2.5). Ambulance calls count too.
- **Today's good deeds**: three goals per game day (e.g. "Help 3 people", "Find 2 hidden lanterns", "Show a visitor the way");
  all three = +75 bonus.
- **Hidden lanterns**: 45 glowing fawanees tucked into alleys, doorways and corners of Downtown, Islamic Cairo and SUTech;
  milestones at 10, 25 and all.
- **Rank perks**: Helper — sprinting tires you less; Neighbourhood Hero — "lantern sense" on the HUD (40 m);
  City Hero — +25% reputation from deeds; Hero of Egypt — lantern sense 100 m.
- **Feedback**: "+25" pop-ups with the streak, a Hijaz-scale fanfare for a new rank, chimes — all made in code (no audio files needed;
  a real clip in `Resources/HoE_Audio` replaces any of them). Passers-by wave and cheer after a good deed.
- **Teamwork**: when Zain and Nour finish a deed within 15 m of each other it pays x1.2 more (a reason to play together).
- **"My Cairo" photo album**: gold camera stands with a clear view of the landmarks (Talaat Harb statue, Groppi, Café Riche,
  Abou Tarek, Al-Hussein, Khan el-Khalili, El-Fishawy, Al-Azhar, SUTech's Main Building). Press Interact: flash, shutter, and the
  real photo slides in as a polaroid with the landmark's fact. New landmarks +20; the photos are saved as PNGs in the player's
  `Album` folder (Application.persistentDataPath) to keep.

### F. Weekend in Madinaty — ويك إند في مدينتي
Every **Thursday night, Friday and Saturday**, Madinaty (the big new city east of Cairo) fills up with young people. The open-air mall area, cafés and wide roads get crowded, and problems start: street racing and drifting, cars blasting music, parking chaos, arguments between groups, and litter everywhere the next morning.

**The heroes' role:** Zain and Nour join the **Weekend Crew**, young volunteers who work with Madinaty's community security and the traffic police to keep the weekend fun and safe. The idea behind it: the Gen Z boys aren't villains. Most of them are bored, want to be seen, and have nowhere to put their energy, so the heroes **win them over** instead of fighting them. A **Youth Respect** meter tracks how well it's going.

| Mission | Gameplay |
|---|---|
| **Drift Night** | Boys are drifting and racing on the public roads at night. Challenge their leader to a race, but on a proper closed track at a weekend event the heroes organise. Win, and the racing moves off the streets for good. |
| **Speaker Wars** | Two groups of cars blasting music against each other near the cafés, and tension is rising. Talk them down with **AI dialogue**: the boys answer in real Gen Z Egyptian slang (written live by the local AI model), and what you say decides whether it calms down or escalates. If it gets serious, call security; the player never fights. |
| **Parking Chaos** | Thursday night gridlock at the mall entrance. Zain directs traffic, Nour's drone spots free parking places and sends them to drivers' phones. Clear the jam before an ambulance needs to get through. |
| **The Lost Phone / Lost Kid** | Something or someone lost in the weekend crowd: use clues, CCTV and the drone. |
| **Saturday Morning Clean-up** | After the weekend, recruit the same boys you met to clean up. Each one you won over earlier shows up to help. |
| **Respect for Everyone** | A group bothers girls and families walking by. Nour and Zain step in with words, protect the people being bothered, and report it to security, showing that respect is the cool thing to do. |

**The payoff:** once the Youth Respect meter is high, the Madinaty boys become **volunteers** themselves. They show up to help in later disaster missions (floods, the earthquake), bringing their cars, phones and drones. The "problem kids" turn into heroes, which is the message of the whole game.

**Weekday vs weekend:** on weekdays Madinaty is calm (families, schools, joggers, the bus network). On weekends the AI Director switches it to "busy mode": more cars, more young NPCs, and random weekend incidents.

**On the map:** Madinaty and New Cairo, reached by the **Suez Road / Ring Road** flyovers. Build it from OpenStreetMap like the other districts, with its real malls, cafés and shops.

---

## 5. Ramadan Nights & Eid — ليالي رمضان والعيد

This is the emotional heart of the game and its biggest difference from every other open-world game. For one in-game month the whole map transforms, and the missions are about generosity, family and neighbours. It's also the strongest part to show in the college presentation, because nobody has seen Ramadan in an open-world game before.

### 5.1 How the city changes
| Time | What players see and hear |
|---|---|
| **The days before** | Families and kids hang decorations, lantern sellers fill the streets, shops stock dates, qamar el-din, nuts and dried fruit. Decorations appear gradually, district by district, and the heroes can help put them up. |
| **Daytime** | Quieter streets, shops with Ramadan offers, people preparing food, traffic building up toward the afternoon. |
| **The last hour before Iftar** | The craziest traffic of the year. Everyone rushes home, and young volunteers at junctions hand dates and water to drivers. |
| **Maghrib / Iftar** | The Adhan and the Iftar cannon (Midfa' el-Iftar) from the Citadel, then the streets go almost **silent and empty**: a magical, golden moment you can only get in Egypt. |
| **After Iftar** | The city explodes with life: Taraweeh crowds, cafés, kids with lanterns singing, El-Moez Street, Al-Hussein and Khan el-Khalili packed until dawn. |
| **Suhoor** | Ful carts and late-night food, and the **Mesaharaty** walks the alleys with his drum, calling residents by name to wake up for suhoor. |

**Decorations (art list):** fawanees (lanterns) of every size, from small kids' lanterns to giant ones on buildings; khayamiya fabric (the colourful tentmakers' patterns) wrapping streets and tents; string lights zig-zagging between balconies across alleys; crescent and star shapes; paper garlands made by kids; Ramadan tents; decorated mosque minarets; Mawa'ed el-Rahman (free charity iftar tables) along the streets.

**From the real reference photos** (`Reference/Ramadan/ramadan_ref_01–07.jpg`):
- **Foil fringe canopies:** dense layers of shiny **gold and red foil fringe garlands** strung across the whole street, so thick they form a sparkling ceiling, with red fanous hanging in the middle (ref 01, 03).
- **Triangle bunting:** criss-crossing strings of **colourful triangle pennants** (red, yellow, green, white, blue) with warm bulbs between them, over old stone alleys in Islamic Cairo; daytime streets have layers of **printed bunting** with fanous and khayamiya patterns, plus blue, pink and silver tinsel (ref 04, 05).
- **Light curtains:** curtains of **warm fairy lights** and vertical **"icicle" light strings** across the street, sometimes with a **giant crescent and star made of lights** in the middle (ref 02, 07).
- **Downtown facades:** historic Downtown buildings lit in **purple and blue**, with a **golden glowing crescent in every arch** (ref 06): the look for Zain's neighbourhood.
- **Street life at night:** after Iftar the decorated streets fill with shoppers, stalls and yellow **tuk-tuks** squeezing between parked cars (ref 07).
- **Decorating is a community activity:** **kids and teenagers hang the garlands themselves**, climbing wooden ladders in the alley (ref 01). This becomes the mission **"Decorate the Hara" (زينة الحارة)**: the heroes help the neighbourhood kids string up foil garlands, bunting and lights across their alley before the first night of Ramadan, choosing colours and patterns, which then stay in the world for the whole month.

**Real places for Ramadan content:** El-Moez Street, Al-Hussein and Al-Azhar, Bab Zuweila and **Taht el-Rab'** (the old lantern makers' area), Sayeda Zeinab, the Citadel cannon, plus Alexandria's Corniche and Mansheya when that region opens.

### 5.2 Ramadan missions
| Mission | Gameplay |
|---|---|
| **Iftar Rush** | Deliver hot meals to families across Cairo before Maghrib. Timed driving through the pre-iftar traffic; Nour hacks lights, Zain drives. Bonus if the food arrives hot. |
| **Mawa'ed el-Rahman** | Help a neighbourhood set up a charity iftar table: collect tables and chairs, cook with the uncle who runs it, seat everyone before the Adhan. |
| **Ramadan Bags (Shanta Ramadan)** | Pack and deliver food bags to families in need without embarrassing them. Discreet deliveries, a quiet knock and a smile. |
| **The Lantern Workshop** | In Taht el-Rab', learn to build a fanous from tin and coloured glass (crafting mini-game). Your lanterns then appear on the streets and on your family's balcony. |
| **The Lost Mesaharaty** | The old Mesaharaty is sick tonight; Zain takes over his drum route through the alleys and has to remember the residents' names. Nour's drone maps the route. |
| **Cannon Crew** | Help the Citadel team get the Iftar cannon ready on time (puzzle + timing). |
| **Volunteers at the Junction** | Hand dates and water to drivers stuck at sunset. Reaction-speed mini-game, with a big reputation reward. |
| **Taraweeh Traffic** | Help traffic police manage the crowds and parking around a big mosque after Isha. |
| **Ramadan Football Cup (Dawra Ramadaniya)** | The neighbourhood night tournament: build a team with friends from your area, play matches after Taraweeh. |
| **Ramadan Riddles (Fawazeer)** | A nightly riddle about Egyptian history and places, written fresh each night by the AI. Solving it unlocks a location on the map. |
| **Suhoor Run** | Bring ful and ta'ameya from the famous late-night cart to the family before Fajr. |
| **Last Ten Nights** | Calm story missions about generosity: visit the elderly, help at an orphanage, reconcile two neighbours who stopped talking. |
| **Decorate the Hara** (زينة الحارة) | Before the first night of Ramadan, help the neighbourhood kids decorate their alley: hold the ladder, string foil garlands, bunting and light curtains from balcony to balcony, and hang the big fanous in the middle. Choose colours and patterns; your design lights up every night of the month. |

### 5.3 Eid al-Fitr — العيد
| Moment | Gameplay |
|---|---|
| **Kahk Night** | The night before Eid, the whole family bakes kahk and ghorayeba together. A cooking mini-game where cousins, aunts and Teta all help, and both players can join in. Trays then go to the neighbourhood oven. |
| **New Clothes** | Shopping for Eid clothes in Downtown or Al-Ataba: a customisation chance for Zain and Nour. |
| **Eid Prayer Morning** | Takbeerat at dawn, crowds in the squares, balloons and kids everywhere (NPCs pray; the player watches respectfully and helps the crowd and the elderly, prayer is not a mini-game). |
| **Eidiya** | The family gives the kids Eidiya. The heroes give it to younger cousins, and the cousins then come with you on Eid outings. |
| **Eid Outings** | Felucca rides on the Nile, parks, the zoo, Al-Azhar Park, cinema, Alexandria beach. Each is a small free-roam activity for the family. |
| **Family Visits** | Drive the whole family around to visit relatives, with sweets on every table and a funny AI-driven conversation at each house. |

**Eid al-Adha** comes later in the year: the return of pilgrims from Hajj (decorated houses and doorways), sharing meat with neighbours and people in need, big family lunches with fatta. Any sacrifice happens **off-screen**: the focus is on giving and family.

### 5.4 Family homes — the heart of the game
- **Zain's family in Downtown Cairo (وسط البلد)**: a big old apartment with high ceilings in one of the classic early-1900s buildings near Talaat Harb Square: a wooden elevator that barely works, a wide balcony over the busy street, the bawab (doorman) downstairs who knows everyone. Dad (works in a printing shop nearby), Mum, a little sister who adores lanterns, and **Gedo** (grandpa), who tells stories about the 1970s and 80s.
- **Nour's family in Alexandria, by the Corniche (الكورنيش)**: a flat in an old seafront building near Raml Station, with a balcony looking straight over the Corniche and the Mediterranean. You hear the waves and the yellow tram, and in winter the storm waves splash the road below. Mum is a doctor, Dad runs a small fish restaurant, a teenage brother, and **Teta** (grandma) in charge of the kahk recipe.
- **The Iftar table**: every Ramadan story chapter ends at the family table. Everyone waits for the Adhan with the food served, then there's laughter, dates and qamar el-din, and stories about the day's mission.
- **The big Eid gathering**: at the end of the season both families gather together. It's the payoff of the season and the friendship of the two heroes.
- **The neighbours**: Aunt Mona upstairs sends a plate of food, and you must send the plate back full (a sweet little tradition as a mini-quest). Uncle Girgis, the Coptic neighbour, joins Iftar, as so many Egyptian Christians do, and the family visits him at Coptic Christmas (7 January). Egyptian unity is shown naturally, not lectured.
- **AI family conversations**: family members remember what you did in missions and talk about it at the table (AI NPC dialogue with each member's personality and memories).

### 5.5 Sounds, food and music
- **Food that appears everywhere** (also gives energy/buffs): dates, qamar el-din, kharoub, sobia, tamr hindi, konafa, qatayef, basbousa, ful, ta'ameya, fatta, kahk, ghorayeba, biscuits.
- **Sounds**: Adhan from a recorded muezzin (licensed, at real times), the cannon, the Mesaharaty drum, kids singing with lanterns, café chatter, Takbeerat on Eid morning.
- **Music**: use the **classic Ramadan and Eid songs** as background music on the streets, in cafés, on car radios and in family homes. That nostalgic sound is the soul of the season.
  - **College project**: use them in the build and the class presentation. Credit each song (singer, composer, lyricist) in the report and in the game's credits screen.
  - If you upload a gameplay video to YouTube, its automatic copyright system may mute or flag the parts with the songs. Keep an extra copy of the video without music, or upload it as unlisted.
  - **Only if the game is published later**: get permission for each song from its rights holders (the songwriters' heirs, Egypt's authors' society SACERAU, and the record label that owns the recording).
  - **Main theme: "Hena Masr" (هنا مصر)**, the song from **Banque Misr's 2026 campaign**. Its message (Egypt is home and where the heart returns) matches the game perfectly. Use it for:
    - the **opening**: the Cesium flight from space down into Egypt;
    - the **trailer / gameplay video** for the presentation;
    - the **ending**: both families together at the Eid gathering, then the credits.
  - Credit it properly in the report and credits (singer, composer, lyricist, and that it comes from Banque Misr's 2026 campaign). Banque Misr branches and ATMs can appear in the streets like other real brands; just keep the title screen and menus the game's own, so it isn't mistaken for an official bank game.
  - Optionally add a few **new original songs** too, as the game's own theme.

### 5.6 Respect and accuracy
- Hire a cultural/religious advisor to review all Ramadan and Eid content.
- No mocking, no comedy about worship itself; prayer is shown with respect and is never a mini-game.
- Fasting has **no gameplay penalty** (no hunger meter), so kids and non-fasting players can all enjoy it.
- Ramadan includes everyone: Muslim and Christian neighbours, tourists invited to iftar, people who are not fasting.

### 5.7 How it works technically
- **Season system**: the game reads the real Hijri date and switches the city into Ramadan or Eid automatically during the real month. There's also a **"Ramadan Nights" story chapter** that can be played any time of year.
- **Content packs**: Ramadan/Eid decorations, NPC schedules and audio are an Addressables pack, so they can be updated every year without patching the whole game.
- **Decorations**: string lights and fabric placed along streets with the **Splines** package, giant lanterns as prefabs; lantern glow uses emissive materials + baked light probes so it stays fast on modest PCs.
- **Crowds and timing**: NPC schedules follow the real sunset time: busy before iftar, empty at Maghrib, packed after Taraweeh.

### 5.8 Release opportunity (only if published later)
Ramadan moves about 11 days earlier each year. Ramadan 2028 is expected to start around **late January 2028**, which lines up with the end of the vertical slice. Plan a **free "Ramadan Nights" demo** (Islamic Cairo + family homes + 5 Ramadan missions + Eid morning) for Ramadan 2028 as the game's first public release and marketing campaign. Exact dates depend on the moon sighting, so confirm them closer to the time.

---

## 6. AI — taking it to the next level

| System | Technology | What players see |
|---|---|---|
| **Talking NPCs** | A free, open-source language model running on the player's own PC (Ollama + Qwen 2.5), through the game's small local server | Talk freely to shopkeepers, witnesses, tourists, police officers — in Egyptian Arabic (عامية) or English. Witnesses give real clues based on what they "saw". No internet, no API key, no cost. |
| **AI Director** | Unity Behavior + C# rules | Watches the players' skill and the city state, spawns emergencies, adjusts difficulty, keeps pacing exciting. |
| **Smart thieves & traffic** | ML-Agents (reinforcement learning) + Inference Engine (runs on the player's PC) | Thieves learn to escape through alleys; drivers behave like real Cairo traffic (honking, lane-weaving) but stay safe for gameplay. |
| **AI partner** | Unity Behavior + NavMesh | In single-player, the other hero follows, helps and reacts to your orders. |
| **Mission variety** | The same open-source model (a larger one such as Qwen 2.5 7B/14B on a dev PC), used offline during development | Generates side-mission variations and dialogue lines that the team **reviews before they go in the game**. |

### Open-source model setup (default: free, local)
- **Why open source:** free to run, works offline, nothing leaves the player's PC (good for kids' privacy), and the licences allow shipping (Qwen 2.5 and Llama 3.2 are open-weight models with permissive licences; check each licence before a commercial release).
- **Runtime:** [Ollama](https://ollama.com) (free, open source) serves the model on the PC; the game's local server (`Server/`, `run_server.ps1`) talks to it through the standard OpenAI-compatible API, so **LM Studio** or **llama.cpp** (`llama-server`) work too.
- **Live NPC dialogue:** `qwen2.5:3b` by default (about 1.9 GB, fits the Quadro K2200's 4 GB and answers in Egyptian Arabic and English); `qwen2.5:7b` on PCs with an 8 GB+ GPU for better Arabic; `llama3.2:3b` as an alternative. Short replies (1–3 sentences, max 400 tokens) keep it fast.
- **Offline mission/dialogue writing:** a bigger open model (e.g. `qwen2.5:14b`) on a dev PC; the team reviews every line before it goes in the game.
- **Prompt layout:** each NPC gets a long, fixed system prompt (world lore, the NPC's personality, the content rules, the current mission facts) first, the changing things (time of day, what the player just said) after it; local servers cache that prefix too.
- **Safety rules in the prompt:** stay family-friendly, never encourage crime, stay in character, short answers, never invent real people. Small models drift more than big ones, so the server also cleans replies (no stage directions, no hidden reasoning, length cap) and Unity falls back to a pre-written line on any problem.
- **Optional:** the server can still use the Claude API (`run_claude.ps1`, needs a key that lives only on the server, never in the Unity build) if the team wants to compare quality.
- **Offline mode:** every NPC also has pre-written lines so the game works with no internet.
- **Kids' privacy:** don't send names, voices or personal data of players; follow Egyptian data-protection law and app-store rules.
- Optional later: Arabic voice (speech-to-text + text-to-speech) so players can talk with a microphone.

---

## 7. Two-player design

| Mode | How | When |
|---|---|---|
| **Local split-screen** | Unity Input System `PlayerInputManager` (2 gamepads, or keyboard + gamepad) + 2 Cinemachine cameras | Prototype (Phase 1) |
| **Online co-op** | Netcode for GameObjects + Unity Relay/Lobby (Multiplayer Services) | After the vertical slice |
| **Drop-in / drop-out** | Second player can join or leave any time; AI takes over the other hero | Phase 2 |

Shared vehicles: one drives, the other operates the drone / hose / medical kit from the passenger seat.

---

## 8. Technology stack (installed in the project)

| Area | Package | Purpose |
|---|---|---|
| Engine | **Unity 6.3 LTS** (6000.3.29f1) | Long-term-support version, stable for 2+ years |
| Graphics | **URP** (Universal Render Pipeline) | Realistic-looking yet runs on modest PCs; can move parts to higher quality later |
| Real map | **Cesium for Unity** | Real-world terrain, imagery, buildings; floating origin for a country-size world |
| Map building | **ProBuilder, Terrain Tools, Splines** | Block out districts, sculpt terrain, roads/rail/Nile paths |
| 3D import | **FBX Exporter, glTFast** | Bring models from Blender / Mixamo / Sketchfab |
| Characters | **Animation Rigging, Cinemachine, Timeline** | Realistic character IK (hands on steering wheel, carrying people), cameras, cutscenes |
| Players | **Input System, Multiplayer Play Mode** | 2 local players; test online with multiple editor players |
| Online | **Netcode for GameObjects, Multiplayer Services** | Online co-op |
| AI | **AI Navigation, Behavior, ML-Agents, Inference Engine** | Pathfinding, NPC brains, trained thieves/traffic, on-device AI models |
| Content | **Localization, Addressables** | Arabic + English (right-to-left text), streaming of map regions |
| Tools | **Newtonsoft JSON, Recorder, Memory Profiler, Burst, Mathematics** | Talk to the AI server, record trailers, performance |

### Free tools & assets to add by hand (need your accounts)
These can't be installed automatically because they need your login:
1. **Unity Hub sign-in** → activate the free *Personal* licence.
2. **Cesium ion** account (free) → in Unity: *Cesium → Connect to Cesium ion*.
3. **Unity Asset Store** (free):
   - *Starter Assets – ThirdPerson* (ready third-person controller to start with)
   - *UMA 2* (customisable realistic characters) — or buy *Character Creator* from Reallusion later for top-quality heroes
4. **Mixamo** (free, Adobe account) — hundreds of animations: running, climbing, carrying, swimming, driving.
5. **Blender + Blosm add-on** (Blender installed; Blosm from its official page) — import OpenStreetMap of Cairo into Blender.
6. **RTL TextMeshPro** (free, GitHub) — correct Arabic letter joining in UI.
7. **Quixel Megascans / Poly Haven** — free realistic textures (sand, stone, old plaster, asphalt).

### Open-source and free assets first
- **3D models:** prefer CC0 / open sources: **Kenney**, **Quaternius**, **Poly Haven** (models, HDRIs), **ambientCG** (textures), plus the team's own **Blender kits** (`Tools/blender_build_*.py`: roadside, Ismailia-road compounds, hospital/school/hypermarket, buses, shop fronts), which belong to the project.
- **Downloaded models with restrictive licences** (Sketchfab *Standard* / *CC BY-NC*, RenderPeople free) are fine for the private college build but must be **replaced by CC0 or own models before any public release**; `ThirdParty/CREDITS.md` and `Art/CREDITS_Sketchfab.md` list each one.
- **AI models:** open-weight language models through Ollama (see section 6); no paid API is needed to play.

---

## 9. Your PC — honest note
Your graphics card is an **NVIDIA Quadro K2200 (4 GB, from 2014)**. It's fine for learning, building the map layout, coding and testing at low settings, but realistic lighting and Cesium photorealistic tiles will be slow. For the "realistic showcase" part, plan for at least an **RTX 4060 / 5060 class GPU (8 GB+)**. 32 GB RAM is good. The project lives on drive G: (680 GB free) — good.

---

## 10. Roadmap (full game, if it continues after college)

The college build in section 0 covers roughly Phase 0, part of Phase 1 and the Ramadan part of Phase 2.

| Phase | Length (small team of 3–6) | Done when |
|---|---|---|
| **0 — Setup** | 2 weeks | Unity installed, packages listed in the project, accounts made, Git with LFS, folder structure |
| **1 — Prototype** | 2–3 months | Downtown Cairo greybox, Zain & Nour controllable, split-screen, one car + ambulance, drone, 3 missions (one rescue, one police chase, one Iftar Rush) |
| **2 — Vertical slice** | 4–6 months | Giza + Islamic Cairo looking final, Zain's family home, Ramadan decorations + season system, AI NPC dialogue working via server, AI Director, 10 missions, trailer |
| **2b — "Ramadan Nights" free demo** | for Ramadan 2028 (~late Jan 2028) | Islamic Cairo in Ramadan, both family homes, 5 Ramadan missions, Kahk Night + Eid morning |
| **3 — Alpha** | 6–9 months | Alexandria + desert road, online co-op, full first story act, Arabic/English |
| **4 — Beta** | 4–6 months | Luxor & Aswan, polish, performance, testing with real players (schools, youth centres) |
| **5 — Launch (PC)** | — | Steam + Egyptian launch partners; later consoles; maybe a lighter mobile version |
| **Post-launch** | ongoing | Sinai/Red Sea, Siwa, yearly Ramadan & Eid packs, Eid al-Adha, Sham El-Nessim, Coptic Christmas, national holidays |

### Team roles to find
Unity programmer, 3D environment artist (Egyptian architecture), character artist/animator, game designer/writer (Egyptian Arabic), sound designer, composer (original Ramadan & Eid songs), cultural/religious advisor, QA. Partnerships worth approaching: Egyptian Red Crescent, Civil Protection, Ministry of Tourism & Antiquities, ITIDA / game-dev incubators — real partners make the safety content accurate and help with approvals.

---

## 11. First steps this week
1. Open **Unity Hub**, sign in, activate Personal licence.
2. Open the project `G:\GTA Egypt\HeroesOfEgypt` (packages are already listed and download automatically on first open).
3. Create a free **Cesium ion** account, connect it, add a *Cesium World Terrain + Bing Maps* tileset, and fly to Tahrir Square (lat 30.0444, lon 31.2357).
4. Import *Starter Assets – ThirdPerson* and walk around real Cairo.
5. Download Zain & Nour placeholder characters + animations from Mixamo.
6. Set up 2-player split-screen with `PlayerInputManager`.
