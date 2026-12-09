using System.Collections;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// A rental jet car at the Corniche dock: step in (Interact) and it is yours for a few minutes on the Nile. Reminders
    /// near the end; when time is up the boat is brought back to its mooring and the hero steps onto the dock. Bringing
    /// it back earlier and stepping off at the dock ends the rental.
    /// </summary>
    [RequireComponent(typeof(DrivableCar))]
    public class BoatRental : MonoBehaviour
    {
        public float minutes = 8f;
        public string colourName = "jet car";
        public Vector3 mooringPosition;
        public Quaternion mooringRotation;

        DrivableCar _car;
        Boat _boat;
        float _left, _idle;
        bool _active, _warned2, _warned30, _returning;

        static bool HeroWithin(Vector3 p, float r)
        {
            foreach (var h in StoryHeroes.All()) if (h && Vector3.Distance(h.transform.position, p) < r) return true;
            return false;
        }

        void Awake()
        {
            _car = GetComponent<DrivableCar>();
            _boat = GetComponent<Boat>();
        }

        void Update()
        {
            if (!_active)
            {
                if (_car.Driver != null)
                {
                    _active = true; _left = minutes * 60f; _warned2 = _warned30 = false;
                    StoryEvents.Toast($"The {colourName} is yours for {minutes:0} minutes on the Nile - have fun! Bring it back to the dock any time.");
                    return;
                }
                // left somewhere after a ride: the dock boys tie it up again once nobody is around
                if (_boat && _car.Passengers.Count == 0 && (transform.position - mooringPosition).sqrMagnitude > 2.5f)
                {
                    _idle += Time.deltaTime;
                    if (_idle > 15f && !HeroWithin(transform.position, 30f) && !HeroWithin(mooringPosition, 12f)) { _boat.ResetTo(mooringPosition, mooringRotation); _idle = 0f; }
                }
                else _idle = 0f;
                return;
            }
            if (_returning) return;
            _left -= Time.deltaTime;
            if (_car.Driver == null && _car.Passengers.Count == 0)
            {
                _active = false;
                StoryEvents.Toast("Thanks for riding with Nile Jet Cars!");
                return;
            }
            if (!_warned2 && _left < 120f) { _warned2 = true; StoryEvents.Toast("Two minutes left on your jet car rental"); }
            if (!_warned30 && _left < 30f) { _warned30 = true; StoryEvents.Toast("30 seconds left - head back to the dock"); }
            if (_left <= 0f) StartCoroutine(BringBack());
        }

        IEnumerator BringBack()
        {
            _returning = true;
            StoryEvents.Fade(1f, 0.5f);
            yield return new WaitForSecondsRealtime(0.6f);
            if (_boat) _boat.ResetTo(mooringPosition, mooringRotation);
            yield return new WaitForFixedUpdate();
            foreach (var h in StoryHeroes.All()) if (h && h.CurrentVehicle == _car) h.ExitVehicle();
            StoryEvents.Toast("Time's up! The dock boys tied your jet car up again. Come back any time.");
            StoryEvents.Fade(0f, 0.6f);
            _returning = false; _active = false;
        }
    }

}
