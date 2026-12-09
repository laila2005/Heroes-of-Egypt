using HeroesOfEgypt.Players;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// Something you can sit on: an ahwa chair, a plastic chair on the pavement, a bench. Heroes press Interact to sit
    /// (Interact or move to stand up); pedestrians take free seats on their own. The sitter faces the chair's +Z
    /// (cafe chairs are turned to face their table).
    /// </summary>
    public class Seat : MonoBehaviour, IInteractable, IHasPrompt
    {
        [Tooltip("Height of the seat surface above the chair's lowest point.")]
        public float seatHeight = 0.46f;
        [Tooltip("Turn the sitter by this much if a chair model faces another way.")]
        public float facingYawOffset;

        public Component Occupant { get; private set; }
        public bool Free => Occupant == null;

        Vector3 _centre; float _bottom; bool _measured;

        void Measure()
        {
            var rs = GetComponentsInChildren<Renderer>();
            if (rs.Length == 0) { _centre = transform.position; _bottom = transform.position.y; }
            else
            {
                var b = rs[0].bounds; foreach (var r in rs) b.Encapsulate(r.bounds);
                _centre = b.center; _bottom = b.min.y;
            }
            _measured = true;
        }

        /// <summary>Direction the sitter looks.</summary>
        public Vector3 Facing
        {
            get
            {
                var f = Quaternion.Euler(0f, facingYawOffset, 0f) * transform.forward;
                f.y = 0f;
                return f.sqrMagnitude > 1e-4f ? f.normalized : Vector3.forward;
            }
        }

        /// <summary>Where the sitter's hips go.</summary>
        public Vector3 SeatPoint
        {
            get { if (!_measured) Measure(); return new Vector3(_centre.x, _bottom + seatHeight, _centre.z) - Facing * 0.05f; }
        }

        /// <summary>Where to stand after getting up: behind the chair, or beside / in front of it if a wall is there.</summary>
        public Vector3 StandPoint
        {
            get
            {
                if (!_measured) Measure();
                var c = new Vector3(_centre.x, _bottom + 0.05f, _centre.z);
                var side = Vector3.Cross(Vector3.up, Facing);
                foreach (var off in new[] { -Facing * 0.8f, side * 0.8f, -side * 0.8f, Facing * 0.8f, -Facing * 1.3f })
                {
                    var p = c + off;
                    if (!Physics.CheckCapsule(p + Vector3.up * 0.35f, p + Vector3.up * 1.45f, 0.3f, ~0, QueryTriggerInteraction.Ignore)) return p;
                }
                return c - Facing * 0.8f;
            }
        }

        public bool TryOccupy(Component who)
        {
            if (!Free && Occupant != who) return false;
            Occupant = who;
            return true;
        }

        public void Release(Component who)
        {
            if (Occupant == who) Occupant = null;
        }

        public bool Interact(HeroController hero) => Free && hero.SitOn(this);

        public string Prompt => Free ? "Sit down" : null;
    }

    /// <summary>Optional: the short text shown next to the Interact key when a hero is close ("Talk to Amm Sayed").</summary>
    public interface IHasPrompt
    {
        string Prompt { get; }
    }
}
