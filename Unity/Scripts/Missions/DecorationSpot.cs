using System;
using System.Collections;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// One place in the hara where a decoration goes up (Decorate the Hara): the wooden ladder leaning on one wall, and the
    /// decoration strung across to the facing wall. A hero presses Interact at the ladder to hold it while Mido climbs.
    /// The decoration objects (one per colour choice) stay hidden until the spot is done, then pop in.
    /// </summary>
    public class DecorationSpot : MonoBehaviour, IInteractable, IHasPrompt
    {
        public string label = "Foil garland";
        [Tooltip("Hidden until done; with several variants the players choose one.")]
        public GameObject[] variants;
        public string[] variantNames;
        [Tooltip("Where Mido stands while tying the decoration (on the ladder).")]
        public Transform climbSpot;
        [Tooltip("Where the hero holding the ladder stands.")]
        public Transform holdSpot;
        public float workSeconds = 7f;

        public bool Ready { get; set; }
        public bool Done { get; private set; }
        public bool Working { get; set; }
        public int Chosen { get; private set; }

        public event Action<DecorationSpot, HeroController> HoldRequested;

        public bool HasChoice => variants != null && variants.Length > 1;

        public string Prompt => Ready && !Done && !Working ? "Hold the ladder (" + label + ")" : null;

        public bool Interact(HeroController hero)
        {
            if (!Ready || Done || Working) return false;
            HoldRequested?.Invoke(this, hero);
            return true;
        }

        public void HideAll()
        {
            Done = false; Working = false; Ready = false;
            if (variants != null) foreach (var v in variants) if (v) v.SetActive(false);
        }

        /// <summary>Show the chosen decoration (pop-in unless instant).</summary>
        public void Reveal(int variant, bool instant = false)
        {
            if (variants == null || variants.Length == 0) { Done = true; return; }
            Chosen = Mathf.Clamp(variant, 0, variants.Length - 1);
            for (int i = 0; i < variants.Length; i++) if (variants[i]) variants[i].SetActive(i == Chosen);
            Done = true; Working = false;
            var v = variants[Chosen];
            if (v != null && !instant && isActiveAndEnabled) StartCoroutine(Pop(v.transform));
        }

        static IEnumerator Pop(Transform t)
        {
            var full = t.localScale;
            float k = 0f;
            while (k < 1f && t != null)
            {
                k += Time.deltaTime / 0.45f;
                float s = Mathf.Sin(Mathf.Clamp01(k) * Mathf.PI * 0.5f);
                t.localScale = new Vector3(full.x * Mathf.Max(0.05f, s), full.y * Mathf.Max(0.05f, s), full.z);
                yield return null;
            }
            if (t != null) t.localScale = full;
        }
    }
}
