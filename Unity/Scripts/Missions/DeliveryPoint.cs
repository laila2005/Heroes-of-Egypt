using HeroesOfEgypt.Players;
using UnityEngine;
using UnityEngine.Events;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// A family's door for Iftar Rush (or any delivery). A hero walks into the trigger, or presses
    /// Interact nearby, to hand over the food. Needs a trigger Collider on the same object.
    /// </summary>
    [RequireComponent(typeof(Collider))]
    public class DeliveryPoint : MonoBehaviour, IInteractable
    {
        public string familyName = "Family El-Masry";
        public string familyNameArabic = "عيلة المصري";
        public bool deliverOnEnter = true;
        public GameObject marker;          // floating lantern icon shown while active

        public UnityEvent onDelivered = new UnityEvent();

        public bool Active { get; private set; }
        public bool Delivered { get; private set; }
        System.Action<DeliveryPoint, HeroController> _callback;

        void Reset() { GetComponent<Collider>().isTrigger = true; }

        public void Activate(System.Action<DeliveryPoint, HeroController> callback)
        {
            Active = true; Delivered = false; _callback = callback;
            if (marker) marker.SetActive(true);
        }

        public void Deactivate()
        {
            Active = false; _callback = null;
            if (marker) marker.SetActive(false);
        }

        void OnTriggerEnter(Collider other)
        {
            if (!deliverOnEnter) return;
            var hero = other.GetComponentInParent<HeroController>();
            if (hero) Interact(hero);
        }

        public bool Interact(HeroController hero)
        {
            if (!Active || Delivered) return false;
            Delivered = true;
            if (marker) marker.SetActive(false);
            onDelivered.Invoke();
            _callback?.Invoke(this, hero);
            return true;
        }
    }
}
