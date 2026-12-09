using UnityEngine;

namespace HeroesOfEgypt.Players
{
    /// <summary>
    /// A hero's everyday clothes or their formal ones. Presentation day (the Graduation level) is formal: Zain wears a
    /// suit and tie, Nour a navy coat and polished shoes with her hijab. The story director sets <see cref="Formal"/>
    /// for each chapter, and every hero follows it, also one who joins later. The builder fills in the parts: whole
    /// meshes that are only worn with one outfit (Zain's suit, on his own skeleton), and materials that change
    /// (Nour's coat and shoes). The hijab colour from the hero page is left as it is.
    /// </summary>
    public class HeroOutfit : MonoBehaviour
    {
        /// <summary>Formal clothes for every hero (set per chapter).</summary>
        public static bool Formal { get; set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() => Formal = false;

        [Tooltip("Worn only with the everyday clothes.")]
        public GameObject[] casualParts = new GameObject[0];
        [Tooltip("Worn only with the formal clothes.")]
        public GameObject[] formalParts = new GameObject[0];
        [Tooltip("Renderers whose materials change.")]
        public Renderer[] renderers = new Renderer[0];
        [Tooltip("Each everyday material and the formal one that takes its place (same index).")]
        public Material[] casualMaterials = new Material[0];
        public Material[] formalMaterials = new Material[0];

        int _shown = -1;

        void OnEnable() => _shown = -1;

        void LateUpdate()
        {
            int want = Formal ? 1 : 0;
            if (want != _shown) Apply(Formal);
        }

        public void Apply(bool formal)
        {
            _shown = formal ? 1 : 0;
            foreach (var g in casualParts) if (g && g.activeSelf == formal) g.SetActive(!formal);
            foreach (var g in formalParts) if (g && g.activeSelf != formal) g.SetActive(formal);
            var from = formal ? casualMaterials : formalMaterials;
            var to = formal ? formalMaterials : casualMaterials;
            int n = Mathf.Min(from.Length, to.Length);
            foreach (var r in renderers)
            {
                if (!r) continue;
                var mats = r.sharedMaterials;
                bool changed = false;
                for (int s = 0; s < mats.Length; s++)
                    for (int i = 0; i < n; i++)
                        if (mats[s] == from[i] && from[i] && to[i]) { mats[s] = to[i]; changed = true; break; }
                if (changed) r.sharedMaterials = mats;
            }
        }
    }
}
