using HeroesOfEgypt.UI;
using UnityEngine;

namespace HeroesOfEgypt.Players
{
    /// <summary>
    /// Nour's look options: the colour of her hijab (white, pink, peach, beige), picked on the title screen's hero page and
    /// saved in GameSettings. Sits on Nour's model; the builder fills in which renderer slot is the hijab.
    /// The same component recolours the menu portraits' preview model and the Orientation stand-in.
    /// </summary>
    public class HeroLook : MonoBehaviour
    {
        public struct Option
        {
            public string name, arabic; public Color colour;
            public Option(string n, string a, Color c) { name = n; arabic = a; colour = c; }
        }

        public static readonly Option[] HijabColours =
        {
            new Option("White", "أبيض", new Color32(238, 236, 231, 255)),
            new Option("Pink", "وردي", new Color32(240, 186, 196, 255)),
            new Option("Peach", "خوخي", new Color32(246, 192, 152, 255)),
            new Option("Beige", "بيج", new Color32(214, 191, 160, 255)),
        };

        [Tooltip("The renderer that wears the hijab material, and which material slot it is.")]
        public Renderer hijab;
        public int hijabSlot;
        [Tooltip("-1 = follow the saved setting; 0..3 = a fixed colour (menu portraits).")]
        public int fixedColour = -1;

        Material _own;
        int _shown = -2;

        void OnEnable() { GameSettings.Changed += Refresh; Refresh(); }
        void OnDisable() { GameSettings.Changed -= Refresh; }
        void OnDestroy() { if (_own) Destroy(_own); }

        void Refresh() => Apply(fixedColour >= 0 ? fixedColour : GameSettings.HijabColour);

        public void Apply(int index)
        {
            if (!hijab || index == _shown) return;
            var mats = hijab.sharedMaterials;
            if (hijabSlot < 0 || hijabSlot >= mats.Length || mats[hijabSlot] == null) return;
            if (_own == null) { _own = new Material(mats[hijabSlot]) { name = mats[hijabSlot].name + " (worn)" }; mats[hijabSlot] = _own; hijab.sharedMaterials = mats; }
            var c = HijabColours[Mathf.Clamp(index, 0, HijabColours.Length - 1)].colour;
            if (_own.HasProperty("_BaseColor")) _own.SetColor("_BaseColor", c); else _own.color = c;
            _shown = index;
        }
    }
}
