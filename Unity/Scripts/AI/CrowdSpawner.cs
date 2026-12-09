using UnityEngine;
using UnityEngine.AI;

namespace HeroesOfEgypt.AI
{
    /// <summary>
    /// Fills a neighbourhood with people when the scene starts: picks spots on the NavMesh around this object, spawns
    /// pedestrian prefabs there and gives each one a name, a job and things to say (so every passer-by can be talked to).
    /// Prefab names starting with "W_" are women, the rest men.
    /// </summary>
    public class CrowdSpawner : MonoBehaviour
    {
        public GameObject[] prefabs;
        public int count = 28;
        public float radius = 70f;
        [Tooltip("What the dialogue server is told about this place.")]
        [TextArea] public string placeContext = "Downtown Cairo, Talaat Harb Square, a Ramadan evening shortly before Iftar.";
        public string dialogueServerUrl = "http://localhost:8787";
        public int seed = 1;
        [Tooltip("SUTech campus: students, teaching assistants, staff.")]
        public bool campus;

        void Start()
        {
            if (prefabs == null || prefabs.Length == 0) return;
            var rnd = new System.Random(seed);
            int spawned = 0;
            // a point on the main walkable area (the square), to reject hollow building interiors and roofs
            bool haveHome = NavMesh.SamplePosition(transform.position, out var homeHit, 15f, NavMesh.AllAreas);
            var path = new NavMeshPath();
            for (int tries = 0; tries < count * 10 && spawned < count; tries++)
            {
                var p = transform.position + new Vector3((float)(rnd.NextDouble() * 2 - 1) * radius, 0f, (float)(rnd.NextDouble() * 2 - 1) * radius);
                if (!NavMesh.SamplePosition(p, out var hit, 3f, NavMesh.AllAreas)) continue;
                if (haveHome && (!NavMesh.CalculatePath(homeHit.position, hit.position, new NavMeshQueryFilter { agentTypeID = 0, areaMask = NavMesh.AllAreas }, path) || path.status != NavMeshPathStatus.PathComplete)) continue;
                var prefab = prefabs[rnd.Next(prefabs.Length)];
                if (prefab == null) continue;
                var go = Instantiate(prefab, hit.position, Quaternion.Euler(0f, (float)rnd.NextDouble() * 360f, 0f), transform);
                bool woman = prefab.name.StartsWith("W_");
                var ped = go.GetComponent<Pedestrian>();
                if (ped != null)
                {
                    ped.SetHome(transform.position, radius);
                    var talk = go.GetComponent<NpcDialogueClient>();
                    if (talk != null)
                    {
                        talk.persona = campus ? PersonaFactory.MakeCampus(rnd, woman, out string role) : PersonaFactory.Make(rnd, woman, out role);
                        talk.serverUrl = dialogueServerUrl;
                        talk.missionContext = placeContext;
                        ped.Role = role;
                        go.name = talk.persona.displayName;
                    }
                }
                go.SetActive(true);                                           // prefabs are saved inactive
                spawned++;
            }
            Debug.Log($"[Crowd] {name}: {spawned} people out in the street.");
        }

        void OnDrawGizmosSelected()
        {
            Gizmos.color = new Color(1f, 0.7f, 0.2f, 0.4f);
            Gizmos.DrawWireCube(transform.position, new Vector3(radius * 2f, 2f, radius * 2f));
        }
    }

    /// <summary>Everyday Cairenes for the street: a name, a job, a personality for the AI and offline lines.</summary>
    public static class PersonaFactory
    {
        static readonly string[] Men = { "Amm Sayed", "Hagg Mahmoud", "Mostafa", "Karim", "Ahmed", "Youssef", "Mina", "Ostaz Adel", "Hassan", "Omar", "Abanoub", "Tarek" };
        static readonly string[] Women = { "Om Hany", "Mona", "Salma", "Nadia", "Mariam", "Hagga Fatma", "Dina", "Rana", "Habiba", "Marina", "Nour El-Hoda", "Yasmine" };

        static readonly (string role, string personality, string[] lines)[] MenJobs =
        {
            ("shopkeeper", "Owns a small shop selling Ramadan lanterns and decorations. Chatty, proud of his street, haggles for fun.",
                new[] { "Ramadan Kareem ya basha! A fanous for your mother? I'll give you a good price.", "Kol sana wenta tayeb! This street was the most beautiful in Cairo, and it still is." }),
            ("taxi driver", "A black-and-white taxi driver who knows every street in Downtown and has an opinion on everything.",
                new[] { "Traffic before Iftar? Ya salam... everyone wants to be home at the same minute!", "Ramadan Kareem! Need a ride? I know a shortcut through Kasr El Nil." }),
            ("retired teacher", "A retired Arabic teacher who loves the history of Downtown and Talaat Harb, the founder of Banque Misr.",
                new[] { "See the statue? Talaat Harb built Banque Misr so Egyptians could have their own bank.", "Ramadan Kareem, ya ibni. Study well - Egypt needs young people like you." }),
            ("engineering student", "A Cairo University engineering student, funny, always late, loves football and koshari.",
                new[] { "Ramadan Kareem! I have an exam after Eid... pray for me, ya basha.", "Have you tried Abou Tarek koshari? Best in the world, trust me." }),
            ("ful seller", "Sells ful and ta'ameya from a cart every morning and sobia and dates before Iftar.",
                new[] { "Ful w ta'ameya fresh every morning! Tomorrow come early.", "Before Iftar I sell sobia and tamr hindi. One cup is on me, ya habibi." }),
            ("volunteer", "Hands out dates and water to drivers stuck in traffic at Maghrib, a Ramadan tradition.",
                new[] { "At Maghrib we give dates and water to everyone still on the road. Want to help?", "Ramadan Kareem! Good deeds count double this month." }),
        };
        static readonly (string role, string personality, string[] lines)[] WomenJobs =
        {
            ("mother shopping for Iftar", "Busy mother buying everything for Iftar for a big family gathering. Warm but in a hurry.",
                new[] { "Ramadan Kareem, ya habibti! I still need bread and kunafa before Maghrib!", "The whole family is coming tonight - twelve people! Pray for my kitchen." }),
            ("pharmacist", "Works at the pharmacy on the corner, calm and helpful, knows everyone in the building.",
                new[] { "Ramadan Kareem! Drink a lot of water after Iftar, ok? Doctor's orders.", "If anyone feels dizzy from fasting, bring them to the pharmacy, we'll help." }),
            ("university student", "Studies AI at a university, loves Downtown cafes and photographing old buildings.",
                new[] { "Ramadan Kareem! I'm photographing the old balconies, Downtown is so beautiful at sunset.", "Are you from SUTech? My cousin studies there!" }),
            ("bookseller", "Runs a small bookstall, loves novels by Naguib Mahfouz and talking about books.",
                new[] { "Have you read Naguib Mahfouz? He wrote about these exact streets.", "Ramadan Kareem! A book with your tea is the best Ramadan night." }),
            ("bank employee", "Works at a Banque Misr branch nearby, cheerful, sings 'Hena Masr' when nobody is listening.",
                new[] { "Ramadan Kareem! Hena Masr w hena albi... sorry, I love that song.", "Our branch closes early in Ramadan, everyone runs home for Iftar." }),
            ("grandmother", "A kind grandmother who has lived in the same Downtown flat for fifty years.",
                new[] { "Ya habibi, in my time the whole street shared one big Iftar table.", "Ramadan Kareem! Come, have a date, you look tired." }),
        };

        static readonly (string role, string personality, string[] lines)[] CampusJobs =
        {
            ("first-year student", "A first-year SUTech student, still finding their way around campus, excited about the labs.",
                new[] { "Is this the way to the main hall? I still get lost here!", "Ahlan! Which programme are you in? I'm still deciding between robotics and AI." }),
            ("Cybersecurity student", "A second-year Cybersecurity student who loves capture-the-flag competitions.",
                new[] { "Never click a link from an unknown number, ya basha - that's lesson one.", "We have a CTF this weekend, want to join our team?" }),
            ("CS & AI student", "A Computer Science and AI student training a model for the graduation project.",
                new[] { "My model finally works... at 3 a.m., of course.", "The AI lab is upstairs, they have new GPUs this year!" }),
            ("teaching assistant", "A friendly teaching assistant who knows every lab and every deadline.",
                new[] { "Assignment deadlines are on the portal - don't leave it to the last night!", "Ahlan, need help finding a lab?" }),
            ("security guard", "Amm Ragab, the campus security guard at the gate, kind and strict about student IDs.",
                new[] { "Sabah el-kheir ya awlad! Student ID, please.", "The university bus leaves from the gate at 4 sharp." }),
            ("cafeteria worker", "Runs the cafeteria counter, knows everyone's favourite sandwich.",
                new[] { "Ful sandwich and tea? The usual, ya bash-mohandes?", "The cafeteria gets crowded at 12, come early." }),
            ("robotics club member", "Builds drones and robots in the robotics club, always carrying a screwdriver.",
                new[] { "We're testing a drone in the courtyard later - come see!", "Polytechnic means you build it with your hands." }),
        };

        /// <summary>A student or staff member at SUTech (ElSewedy University of Technology).</summary>
        public static NpcPersona MakeCampus(System.Random rnd, bool woman, out string role)
        {
            var job = CampusJobs[rnd.Next(CampusJobs.Length)];
            var p = ScriptableObject.CreateInstance<NpcPersona>();
            p.displayName = woman ? Women[rnd.Next(Women.Length)] : Men[rnd.Next(Men.Length)];
            if (job.role == "security guard") p.displayName = woman ? "Om Ragab" : "Amm Ragab";
            p.displayNameArabic = "";
            p.npcId = "sutech_" + p.displayName.ToLowerInvariant().Replace(' ', '_') + "_" + rnd.Next(1000);
            p.personality = $"{p.displayName}, a {job.role} at ElSewedy University of Technology (SUTech), the polytechnic on the " +
                            $"Cairo-Ismailia road. {job.personality} Speaks Egyptian Arabic (Masri) and English. Friendly, short replies (1-3 sentences).";
            p.knowledge = "SUTech: Cybersecurity, Computer Science & AI, robotics; hands-on polytechnic. Zain studies Cybersecurity, Nour CS & AI.";
            p.preferredLanguage = NpcPersona.Lang.Auto;
            p.fallbackLines = job.lines;
            role = job.role;
            return p;
        }

        public static NpcPersona Make(System.Random rnd, bool woman, out string role)
        {
            var job = woman ? WomenJobs[rnd.Next(WomenJobs.Length)] : MenJobs[rnd.Next(MenJobs.Length)];
            var p = ScriptableObject.CreateInstance<NpcPersona>();
            p.displayName = woman ? Women[rnd.Next(Women.Length)] : Men[rnd.Next(Men.Length)];
            p.displayNameArabic = "";
            p.npcId = "street_" + p.displayName.ToLowerInvariant().Replace(' ', '_') + "_" + rnd.Next(1000);
            p.personality = $"{p.displayName}, a {job.role} in Downtown Cairo. {job.personality} Speaks Egyptian Arabic (Masri) " +
                            "and simple English, friendly to the young heroes Zain and Nour. Family-friendly, short replies (1-3 sentences).";
            p.knowledge = "It is Ramadan. Iftar is at the Maghrib Adhan. The heroes help people: deliveries, finding lost things, first aid.";
            p.preferredLanguage = NpcPersona.Lang.Auto;
            p.fallbackLines = job.lines;
            role = job.role;
            return p;
        }
    }
}
