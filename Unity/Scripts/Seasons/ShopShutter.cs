using UnityEngine;

namespace HeroesOfEgypt.Seasons
{
    /// <summary>
    /// A shop front that follows the city rhythm: shutters down when closed (e.g. most shops on Friday),
    /// lights and stall goods visible when open. Each shop gets a stable random "rank" so that when
    /// only 15% of shops are open, it's always the same 15%.
    /// Mark bakeries/pharmacies as alwaysOpen.
    /// </summary>
    public class ShopShutter : MonoBehaviour
    {
        [SerializeField] GameObject shutterClosed;
        [SerializeField] GameObject openStateRoot;   // lights, goods outside, shopkeeper
        [SerializeField] bool alwaysOpen;

        float rank;
        bool? lastOpen;

        void Awake()
        {
            var p = transform.position;
            rank = Mathf.Repeat(Mathf.Sin(p.x * 12.9898f + p.z * 78.233f) * 43758.5453f, 1f);
        }

        void Update()
        {
            float fraction = CityRhythm.Instance != null ? CityRhythm.Instance.ShopsOpenFraction : 1f;
            bool open = alwaysOpen || rank < fraction;
            if (lastOpen == open) return;
            lastOpen = open;
            if (shutterClosed != null) shutterClosed.SetActive(!open);
            if (openStateRoot != null) openStateRoot.SetActive(open);
        }
    }
}
