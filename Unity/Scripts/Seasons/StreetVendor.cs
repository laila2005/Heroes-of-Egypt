using UnityEngine;

namespace HeroesOfEgypt.Seasons
{
    /// <summary>
    /// A ful &amp; ta'ameya cart (or any time-based street vendor). Visible only while
    /// CityRhythm says the carts are out (mornings, and at suhoor in Ramadan).
    /// Buying breakfast gives the hero an energy boost.
    /// </summary>
    public class StreetVendor : MonoBehaviour
    {
        public enum VendorKind { FulCart, Other }
        public VendorKind kind = VendorKind.FulCart;
        [Tooltip("The cart model, seller and steam effects.")]
        public GameObject visuals;
        [Tooltip("Energy given to a hero who buys breakfast here.")]
        public float energyBoost = 25f;
        public string sellerNameArabic = "عم سيد";
        public string sellerName = "Amm Sayed";

        public bool IsOpen { get; private set; }

        void Update()
        {
            var r = CityRhythm.Instance;
            IsOpen = r == null || kind != VendorKind.FulCart || r.FulCartsActive;
            if (visuals && visuals.activeSelf != IsOpen) visuals.SetActive(IsOpen);
        }

        /// <summary>Called by the hero's interact action when standing at the cart.</summary>
        public bool TryServe(Gameplay.HeroStats hero)
        {
            if (!IsOpen || hero == null) return false;
            hero.AddEnergy(energyBoost);
            return true;
        }
    }
}
