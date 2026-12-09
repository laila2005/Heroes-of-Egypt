using System.Collections;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// Captain Hamada's Nile tour: talk to him at the dock kiosk and the heroes ride the speedboat as passengers along the
    /// river past the Qasr el-Nil bridge, Gezira island and the Cairo Tower (with a few true facts on the way), then back
    /// to the dock where everyone steps off.
    /// </summary>
    public class NileTour : MonoBehaviour, IInteractable, IHasPrompt
    {
        public DrivableCar boat;
        public Vector3[] route;
        public Vector3 mooringPosition;
        public Quaternion mooringRotation;
        public string captain = "Captain Hamada";
        public float cruise = 0.8f;
        /// <summary>The helm seat's hip point in the boat's model space: the captain sits there during the tour.</summary>
        public Vector3 helmHip = new Vector3(0.5f, 0.66f, 0.2f);

        [System.Serializable] public class Stop { public int waypoint; [TextArea] public string line; }
        public Stop[] commentary;

        bool _busy;

        public string Prompt => _busy || !boat ? null : $"Take a Nile tour with {captain} (3 minutes)";

        public bool Interact(HeroController hero)
        {
            if (_busy || !boat || hero.CurrentVehicle) return false;
            StartCoroutine(Tour(hero));
            return true;
        }

        IEnumerator Tour(HeroController hero)
        {
            _busy = true;
            var auto = boat.GetComponent<BoatAutopilot>();
            if (!auto) auto = boat.gameObject.AddComponent<BoatAutopilot>();
            StoryEvents.Subtitle(captain, "Ahlan wa sahlan! Sit tight - the bridge, Gezira island and the Cairo Tower. Yalla!", 4f);
            boat.BoardAsPassenger(hero);
            foreach (var other in StoryHeroes.All())
                if (other && other != hero && !other.CurrentVehicle && Vector3.Distance(other.transform.position, hero.transform.position) < 10f) boat.BoardAsPassenger(other);
            // the captain steps aboard and takes the helm
            var home = (parent: transform.parent, pos: transform.position, rot: transform.rotation);
            var col = GetComponent<Collider>(); if (col) col.enabled = false;
            var sit = GetComponent<SitPose>();
            transform.SetParent(boat.transform, false);
            transform.localPosition = helmHip - Vector3.up * (sit ? sit.HipHeight : 0.9f);
            transform.localRotation = Quaternion.identity;
            if (sit) sit.sitting = true;
            auto.route = route; auto.loop = false; auto.next = 0; auto.cruise = cruise; auto.enabled = true;
            bool finished = false;
            auto.onFinished = () => finished = true;
            int said = -1;
            while (!finished)
            {
                if (commentary != null)
                    foreach (var c in commentary)
                        if (c.waypoint == auto.next && said < c.waypoint) { said = c.waypoint; StoryEvents.Subtitle(captain, c.line, 6f); }
                if (boat.Passengers.Count == 0) break;                         // everybody stepped off somewhere
                yield return null;
            }
            auto.enabled = false;
            StoryEvents.Fade(1f, 0.4f);
            yield return new WaitForSecondsRealtime(0.5f);
            var b = boat.GetComponent<Boat>();
            if (b) b.ResetTo(mooringPosition, mooringRotation);
            yield return new WaitForFixedUpdate();
            foreach (var h in StoryHeroes.All()) if (h && h.CurrentVehicle == boat) h.ExitVehicle();
            if (sit) sit.sitting = false;
            transform.SetParent(home.parent, true);
            transform.SetPositionAndRotation(home.pos, home.rot);
            if (col) col.enabled = true;
            StoryEvents.Fade(0f, 0.6f);
            StoryEvents.Subtitle(captain, "Hope you enjoyed our Nile! Come back at sunset - it's even more beautiful.", 4f);
            _busy = false;
        }
    }
}
