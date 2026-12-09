using UnityEngine;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// Small things the story remembers between chapters (saved in PlayerPrefs): which garland the kids hung in the
    /// hara, the fanous the heroes made with Amm Hassan, what went back on Tant Mona's plate. Family members and the
    /// graduation panel talk about them later.
    /// </summary>
    public static class StoryMemory
    {
        const string P = "HoE_Story_";

        static string Get(string k) => PlayerPrefs.GetString(P + k, "");
        static void Put(string k, string v) { PlayerPrefs.SetString(P + k, v ?? ""); PlayerPrefs.Save(); }

        /// <summary>Index of the garland chosen for the first spot of the hara (DecorateHara), -1 = not chosen.</summary>
        public static int GarlandChoice
        {
            get => PlayerPrefs.GetInt(P + "Garland", -1);
            set { PlayerPrefs.SetInt(P + "Garland", value); PlayerPrefs.Save(); }
        }

        /// <summary>Shape of the fanous made in Taht el-Rab' ("Abu Welad", "Farouk", "Nigma"), empty = none made yet.</summary>
        public static string LanternShape { get => Get("LanternShape"); set => Put("LanternShape", value); }

        /// <summary>Glass colours of the fanous, as colour indices separated by commas (see LanternCraftUI.Glass).</summary>
        public static string LanternGlass { get => Get("LanternGlass"); set => Put("LanternGlass", value); }

        public static bool HasLantern => !string.IsNullOrEmpty(LanternShape);

        /// <summary>What went back on Tant Mona's plate (FamilyIftar).</summary>
        public static string PlateFilling { get => Get("Plate"); set => Put("Plate", value); }

        /// <summary>Delivered meals that arrived hot in Iftar Rush (0-3).</summary>
        public static int HotMeals
        {
            get => PlayerPrefs.GetInt(P + "HotMeals", 0);
            set { PlayerPrefs.SetInt(P + "HotMeals", value); PlayerPrefs.Save(); }
        }

        public static int[] LanternGlassIndices()
        {
            var s = LanternGlass;
            if (string.IsNullOrEmpty(s)) return new int[0];
            var parts = s.Split(',');
            var r = new int[parts.Length];
            for (int i = 0; i < parts.Length; i++) int.TryParse(parts[i], out r[i]);
            return r;
        }

        public static void Clear()
        {
            foreach (var k in new[] { "Garland", "LanternShape", "LanternGlass", "Plate", "HotMeals" }) PlayerPrefs.DeleteKey(P + k);
            PlayerPrefs.Save();
        }
    }
}
