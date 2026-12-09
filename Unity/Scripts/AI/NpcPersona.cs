using UnityEngine;

namespace HeroesOfEgypt.AI
{
    /// <summary>
    /// Who an NPC is: name, personality, what they know about the current mission, and fallback
    /// lines for when there is no internet. Create via Assets > Create > Heroes of Egypt > NPC Persona.
    /// The text is sent to the game's own dialogue server, which builds the Claude prompt.
    /// </summary>
    [CreateAssetMenu(menuName = "Heroes of Egypt/NPC Persona", fileName = "NpcPersona")]
    public class NpcPersona : ScriptableObject
    {
        public string npcId = "lantern_maker";
        public string displayName = "Amm Hassan";
        public string displayNameArabic = "عم حسن";
        [TextArea(3, 8)]
        public string personality =
            "An old lantern maker in Taht el-Rab' near Bab Zuweila. Warm, proud of his craft, jokes a lot, " +
            "speaks Egyptian Arabic (Masri) and simple English with tourists. Loves Ramadan.";
        [TextArea(2, 6)]
        public string knowledge =
            "Knows how a fanous is made from tin and coloured glass. Saw a pickpocket run toward El-Moez Street.";
        public enum Lang { EgyptianArabic, English, Auto }
        public Lang preferredLanguage = Lang.Auto;
        [Tooltip("Used when offline or if the server fails. Picked in order, then repeated.")]
        [TextArea] public string[] fallbackLines =
        {
            "أهلاً يا بطل! رمضان كريم. تعالى أعلمك تعمل فانوس.",
            "Welcome, hero! Ramadan Kareem. Come, I'll show you how a fanous is made.",
        };
    }
}
