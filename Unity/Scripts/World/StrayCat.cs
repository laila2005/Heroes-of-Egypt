using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// A Cairo street cat with a life of its own (the model has no animations, so the motion is made here): it sits and
    /// breathes, looks around, trots to a new spot nearby with a bobbing gait, and scampers off when a hero comes too
    /// close. Stays within a few metres of home, follows the ground, never walks into walls.
    /// </summary>
    public class StrayCat : MonoBehaviour
    {
        public float roam = 7f;
        public float trotSpeed = 1.1f, fleeSpeed = 3.6f;

        enum State { Sit, Look, Trot, Flee }
        State _state = State.Sit;
        Vector3 _home, _target, _baseScale;
        float _timer, _t, _yawGoal;
        Transform _body;

        void Start()
        {
            _home = transform.position;
            _body = transform.childCount > 0 ? transform.GetChild(0) : transform;
            _baseScale = _body.localScale;
            _yawGoal = transform.eulerAngles.y;
            _timer = Random.Range(1f, 6f);
            _t = Random.value * 10f;
        }

        void Update()
        {
            float dt = Time.deltaTime;
            _t += dt;
            _timer -= dt;

            // a hero too close: run away
            if (_state != State.Flee)
            {
                var hero = StoryHeroes.Nearest(transform.position, out float d);
                if (hero && d < 2.2f && !hero.CurrentVehicle)
                {
                    var away = transform.position - hero.transform.position; away.y = 0f;
                    if (away.sqrMagnitude < 0.01f) away = transform.forward;
                    _target = transform.position + away.normalized * 4.5f;
                    _state = State.Flee; _timer = 2.5f;
                }
            }

            switch (_state)
            {
                case State.Sit:
                    // breathing
                    _body.localScale = new Vector3(_baseScale.x, _baseScale.y * (1f + Mathf.Sin(_t * 2.2f) * 0.015f), _baseScale.z);
                    if (_timer <= 0f) { _state = Random.value < 0.5f ? State.Look : State.Trot; _timer = Random.Range(1.5f, 3f); PickTarget(); _yawGoal = transform.eulerAngles.y + Random.Range(-70f, 70f); }
                    break;
                case State.Look:
                    transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.Euler(0f, _yawGoal, 0f), dt * 3f);
                    if (_timer <= 0f) { _state = State.Sit; _timer = Random.Range(3f, 9f); }
                    break;
                case State.Trot:
                case State.Flee:
                    Move(_state == State.Flee ? fleeSpeed : trotSpeed, dt);
                    if (_timer <= 0f || Flat(transform.position, _target) < 0.3f) { _state = State.Sit; _timer = Random.Range(4f, 10f); _body.localPosition = Vector3.zero; _body.localRotation = Quaternion.identity; }
                    break;
            }
        }

        void Move(float speed, float dt)
        {
            var to = _target - transform.position; to.y = 0f;
            if (to.sqrMagnitude < 0.0001f) return;
            var dir = to.normalized;
            // a wall, bollard or kerb post in the way: stop here
            if (Physics.Raycast(transform.position + Vector3.up * 0.2f, dir, 0.45f, ~0, QueryTriggerInteraction.Ignore)) { _timer = 0f; return; }
            transform.rotation = Quaternion.Slerp(transform.rotation, Quaternion.LookRotation(dir), dt * 8f);
            var p = transform.position + dir * speed * dt;
            if (Physics.Raycast(p + Vector3.up * 1f, Vector3.down, out var hit, 2.5f, ~0, QueryTriggerInteraction.Ignore) && hit.normal.y > 0.6f) p.y = hit.point.y;
            else { _timer = 0f; return; }                                   // a drop: don't walk off it
            transform.position = p;
            // the gait: a quick bob and a little rocking, faster when running
            float f = speed > 2f ? 14f : 9f;
            _body.localPosition = Vector3.up * Mathf.Abs(Mathf.Sin(_t * f)) * (speed > 2f ? 0.05f : 0.03f);
            _body.localRotation = Quaternion.Euler(Mathf.Sin(_t * f * 2f) * 3f, 0f, Mathf.Sin(_t * f) * 2f);
        }

        void PickTarget()
        {
            for (int i = 0; i < 6; i++)
            {
                var c = _home + Quaternion.Euler(0f, Random.Range(0f, 360f), 0f) * Vector3.forward * Random.Range(1.5f, roam);
                if (Physics.Raycast(c + Vector3.up * 1.5f, Vector3.down, out var hit, 3f, ~0, QueryTriggerInteraction.Ignore) && hit.normal.y > 0.8f
                    && Mathf.Abs(hit.point.y - _home.y) < 0.4f) { _target = hit.point; return; }
            }
            _target = _home;
        }

        static float Flat(Vector3 a, Vector3 b) { a.y = b.y = 0f; return Vector3.Distance(a, b); }
    }
}
