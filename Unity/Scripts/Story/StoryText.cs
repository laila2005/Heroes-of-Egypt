using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.UI;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// The story is written with Zain in the lead and Nour as his teammate. When player 1 picks Nour on the title screen she
    /// takes the lead role (HeroJoinManager), and every authored line is mirrored on its way to the screen: the two names
    /// (and their study programmes) swap, and words addressed to the lead change gender (ya ibni / ya binti, habibi /
    /// habibti, my son / my daughter...). Everything authored passes through Mirror: subtitles, toasts, objectives, chapter
    /// cards, NPC opening lines and offline answers, the context sent to the dialogue server, loading tips. Replies the
    /// dialogue server writes are not mirrored (it was already told who is who).
    /// </summary>
    public static class StoryText
    {
        /// <summary>Is Nour in the lead (player 1 picked her)?</summary>
        public static bool LeadIsNour => GameSettings.PlayerHero == HeroId.Nour;

        /// <summary>The name to show for a story role: "Zain" (lead) or "Nour" (partner) as authored.</summary>
        public static string RoleName(HeroId role) => Mirror(role == HeroId.Nour ? "Nour" : "Zain");

        // both directions are applied in one pass, so "Zain" -> "Nour" and "Nour" -> "Zain" never undo each other
        static readonly (string a, string b)[] Pairs =
        {
            // whole phrases first (the longest match wins)
            ("Say hi to the girl by the palm trees", "Say hi to the guy by the palm trees"),
            // the two of them introduce themselves by what they study (the programmes stay with the person)
            ("I build smart things... so I'll need someone to stop people hacking them.", "I keep smart things safe... so I'll need someone who builds them."),
            ("Deal. You make it smart, I make it safe.", "Deal. I make it smart, you make it safe."),
            ("our Nour. She says", "our Zain. He says"),
            ("since he was a baby", "since she was a baby"),
            ("very proud of him and fond of", "very proud of her and fond of"),
            ("thank you, son", "thank you, dear"),
            ("ibn khalti", "bint khalti"), ("Ibn khalti", "Bint khalti"),
            ("w enta tayeb", "w enti tayeba"), ("enta tayeb", "enti tayeba"),
            ("my son", "my daughter"), ("My son", "My daughter"),
            ("ya ibni", "ya binti"), ("Ya ibni", "Ya binti"),
            ("ya basha", "ya hanem"), ("Ya basha", "Ya hanem"),
            ("ya batal", "ya batala"), ("Ya batal", "Ya batala"),
            ("habibi", "habibti"), ("Habibi", "Habibti"),
            ("ykremak", "ykremek"),
            // the heroes' programmes stay with them (Nour studies Computer Science & AI whichever role she plays)
            ("Computer Science & AI", "Cybersecurity"), ("Computer Science and AI", "Cybersecurity_"), ("CS & AI", "Cybersecurity__"),
            // the names
            ("Zain", "Nour"), ("ZAIN", "NOUR"), ("زين", "نور"),
        };

        static Dictionary<string, string> _map;
        static Regex _rx;

        static void Build()
        {
            _map = new Dictionary<string, string>();
            foreach (var (a, b) in Pairs)
            {
                string bb = b.TrimEnd('_');                    // "_" marks one-way entries (several spellings -> one)
                if (!_map.ContainsKey(a)) _map[a] = bb;
                if (b == bb && !_map.ContainsKey(b)) _map[b] = a;
            }
            var keys = _map.Keys.OrderByDescending(k => k.Length).Select(k => (char.IsLetterOrDigit(k[0]) ? @"\b" : "") + Regex.Escape(k) + (char.IsLetterOrDigit(k[k.Length - 1]) ? @"\b" : ""));
            _rx = new Regex(string.Join("|", keys), RegexOptions.CultureInvariant);
        }

        /// <summary>The line as the player should see it (unchanged unless Nour leads).</summary>
        public static string Mirror(string s)
        {
            if (string.IsNullOrEmpty(s) || !LeadIsNour) return s;
            if (_rx == null) Build();
            return _rx.Replace(s, m => _map.TryGetValue(m.Value, out var r) ? r : m.Value);
        }

        public static string[] Mirror(string[] lines)
        {
            if (lines == null || !LeadIsNour) return lines;
            var o = new string[lines.Length];
            for (int i = 0; i < lines.Length; i++) o[i] = Mirror(lines[i]);
            return o;
        }
    }
}
