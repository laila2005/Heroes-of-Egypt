using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.AI;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// Zain volunteers as a paramedic. Whenever a hero drives the ambulance, the siren lights come on and dispatch calls
    /// in a case somewhere in the city (someone fainted while fasting, a boy fell off his bike, a tourist with heatstroke):
    /// drive there (HUD waypoint), get out and help the patient aboard, then drive them to the hospital entrance. A quick,
    /// careful run earns more reputation. Nothing fails harshly: if the heroes leave the ambulance the call simply waits.
    /// Calls repeat while someone keeps driving the ambulance.
    /// </summary>
    public class AmbulanceCallMission : Mission
    {
        [System.Serializable] public class Case
        {
            public string patient = "Amm Fathy";
            public string patientArabic = "عم فتحي";
            public string what = "felt dizzy from the heat";
            public string dispatch = "Ambulance 12, a man fainted outside a café. He has been fasting all day.";
        }

        [Header("Ambulance call")]
        public DrivableCar ambulance;
        public Transform hospitalEntrance;
        public string hospitalName = "Al-Hussein University Hospital";
        public Vector3[] callSpots;
        public GameObject[] patientPrefabs;
        public Case[] cases;
        public SirenLights siren;
        public float pauseBetweenCalls = 20f;
        public float quickMinutes = 4f;
        [Tooltip("The farthest call from the ambulance (metres). The Ambulance Shift asks for closer ones.")]
        public float maxCallDistance = 1500f;

        enum Phase { ToPatient, Helping, ToHospital }
        Phase _phase;
        Case _case;
        Transform _patientMarker;
        GameObject _patient;
        readonly List<GameObject> _bystanders = new List<GameObject>();
        float _cooldown = 8f, _started;
        int _served;

        /// <summary>Over everything while someone drives the ambulance or a patient is aboard; otherwise the call waits
        /// quietly below a good deed in progress (so the HUD never points two ways at once).</summary>
        public override int HudPriority => Driving || _phase != Phase.ToPatient ? 10 : 2;
        bool Driving => ambulance && ambulance.Driver != null;

        public override string Objective
        {
            get
            {
                if (_case == null) return title;
                if (!Driving && _phase == Phase.ToPatient && !AmbulanceNearPatient())
                    return $"Ambulance call waiting: {_case.patient} {_case.what} - get back in the ambulance";
                switch (_phase)
                {
                    case Phase.ToPatient:
                        return AmbulanceNearPatient()
                            ? $"Ambulance call: get out and help {_case.patient} into the ambulance"
                            : $"Ambulance call: {_case.patient} {_case.what} - drive there";
                    case Phase.Helping:
                        return $"Ambulance call: {_case.patient} is aboard - drive to {hospitalName}";
                    default:
                        return $"Ambulance call: {_case.patient} is aboard - drive to {hospitalName}";
                }
            }
        }

        public override Transform ObjectiveTarget =>
            _phase == Phase.ToPatient ? (!Driving && !AmbulanceNearPatient() && ambulance ? ambulance.transform : _patientMarker) : hospitalEntrance;

        protected override void Start()
        {
            base.Start();
            if (siren) siren.on = false;
        }

        void Update()
        {
            if (!ambulance) return;
            bool driving = ambulance.Driver != null;
            if (siren) siren.on = State == MissionState.Active && driving;

            if (State == MissionState.Active && ambulance.Wrecked)
            {
                Fail("The ambulance broke down - another crew is on the way to the patient.");
                return;
            }
            // another story level is on (the Family Iftar right after the shift): no ambulance call pulls the HUD away
            var story = StoryMission.Running;
            bool otherLevel = story != null && !(story is AmbulanceShiftMission);
            if (otherLevel && State == MissionState.Active) { ResetMission(); _cooldown = pauseBetweenCalls; return; }
            if (State != MissionState.Active)
            {
                if (otherLevel || !driving || callSpots == null || callSpots.Length == 0) return;
                _cooldown -= Time.deltaTime;
                if (_cooldown <= 0f) { if (State != MissionState.NotStarted) ResetMission(); Begin(); }
                return;
            }

            switch (_phase)
            {
                case Phase.ToPatient:
                    break;                                                              // the patient's Interact moves us on
                case Phase.Helping:
                case Phase.ToHospital:
                    if (hospitalEntrance && Vector3.Distance(Flat(ambulance.transform.position), Flat(hospitalEntrance.position)) < 16f
                        && Mathf.Abs(ambulance.Speed) < 1.5f)
                        Deliver();
                    break;
            }
        }

        static Vector3 Flat(Vector3 v) => new Vector3(v.x, 0f, v.z);

        /// <summary>The next call comes within this many seconds of someone driving (the Ambulance Shift level starts its
        /// shift with a call, not a wait).</summary>
        public void CallSoon(float seconds) => _cooldown = Mathf.Min(_cooldown, Mathf.Max(0f, seconds));
        /// <summary>No new call for at least this long.</summary>
        public void Hush(float seconds) => _cooldown = Mathf.Max(_cooldown, seconds);

        public bool AmbulanceNearPatient() =>
            ambulance && _patient && Vector3.Distance(Flat(ambulance.transform.position), Flat(_patient.transform.position)) < 18f;

        protected override void OnBegin()
        {
            _case = cases != null && cases.Length > 0 ? cases[Random.Range(0, cases.Length)] : new Case();
            SpawnPatient(PickSpot());
            _phase = Phase.ToPatient;
            _started = Time.time;
            StoryEvents.Subtitle("Dispatch (radio)", _case.dispatch, 6f);
            StoryEvents.Toast("Ambulance call: " + _case.patient);
        }

        /// <summary>A call spot not too close to the ambulance (the nearest is no fun) and not too far, where the ambulance
        /// can pull up: by a street on the car map, not down an alley it does not fit through.</summary>
        Vector3 PickSpot()
        {
            var from = Flat(ambulance.transform.position);
            var order = new List<int>();
            for (int i = 0; i < callSpots.Length; i++) order.Add(i);
            for (int i = order.Count - 1; i > 0; i--) { int j = Random.Range(0, i + 1); (order[i], order[j]) = (order[j], order[i]); }
            int nearest = -1; float nearestD = float.MaxValue;
            foreach (int i in order)
            {
                var s = callSpots[i];
                float d = Vector3.Distance(Flat(s), from);
                if (d < 120f || !CarCanReach(s)) continue;
                if (d < maxCallDistance) return s;
                if (d < nearestD) { nearestD = d; nearest = i; }
            }
            return nearest >= 0 ? callSpots[nearest] : callSpots[order[0]];
        }

        static bool CarCanReach(Vector3 spot)
        {
            if (UI.ObjectiveGuide.CarAgent == 0) return true;
            return UnityEngine.AI.NavMesh.SamplePosition(spot, out _, 6f, UI.ObjectiveGuide.CarFilter);
        }

        void SpawnPatient(Vector3 spot)
        {
            _patientMarker = new GameObject("AmbulanceCall_Patient").transform;
            _patientMarker.position = spot;
            if (patientPrefabs != null && patientPrefabs.Length > 0)
            {
                _patient = Instantiate(patientPrefabs[Random.Range(0, patientPrefabs.Length)], spot, Quaternion.Euler(0f, Random.Range(0f, 360f), 0f));
                Quiet(_patient);
                _patient.SetActive(true);                                       // the people prefabs are saved inactive
                var sit = _patient.GetComponent<SitPose>();
                float drop = 0f;
                if (sit) { sit.sitting = true; drop = Mathf.Max(0f, sit.HipHeight - 0.25f); _patient.transform.position = spot + Vector3.down * drop; }   // sitting on the kerb
                // a solid body: the ambulance stops beside them instead of parking on top of them
                var body = _patient.AddComponent<CapsuleCollider>();
                body.radius = 0.45f; body.height = 1.3f; body.center = Vector3.up * (drop + 0.65f);
                // two worried passers-by keep them company
                for (int k = 0; k < 2; k++)
                {
                    var b = Instantiate(patientPrefabs[Random.Range(0, patientPrefabs.Length)],
                                        spot + Quaternion.Euler(0f, k * 140f + 30f, 0f) * Vector3.forward * 1.3f, Quaternion.identity);
                    Quiet(b);
                    b.SetActive(true);
                    var look = spot - b.transform.position; look.y = 0f;
                    if (look.sqrMagnitude > 0.01f) b.transform.rotation = Quaternion.LookRotation(look);
                    _bystanders.Add(b);
                }
            }
            else _patient = new GameObject("Patient");
            _patient.name = "Patient (" + _case.patient + ")";
            var trigger = _patient.AddComponent<SphereCollider>();
            trigger.isTrigger = true; trigger.radius = 1.6f;
            trigger.center = Vector3.up * (0.6f + (_patient.transform.position.y < spot.y ? spot.y - _patient.transform.position.y : 0f));
            var p = _patient.AddComponent<AmbulancePatient>();
            p.mission = this;
            _patientMarker.SetParent(_patient.transform, true);
        }

        /// <summary>A prefab person as a still extra: no walking, no chatting (the patient's own Interact must win), no colliders.</summary>
        static void Quiet(GameObject go)
        {
            foreach (var b in go.GetComponentsInChildren<Behaviour>(true))
            {
                if (b is AI.Pedestrian || b is AI.NpcDialogueClient) { b.enabled = false; Destroy(b); }
                else if (b is NavMeshAgent) b.enabled = false;
            }
            foreach (var c in go.GetComponentsInChildren<Collider>(true)) c.enabled = false;
        }

        /// <summary>Called by the patient when a hero helps them: they get into the ambulance.</summary>
        public bool HelpAboard(HeroController hero)
        {
            if (State != MissionState.Active || _phase != Phase.ToPatient) return false;
            if (!AmbulanceNearPatient()) { StoryEvents.Toast("Bring the ambulance closer first"); return false; }
            StoryEvents.Subtitle(_case.patient, "Shukran ya ibni... thank you, son. I feel better already.", 4f);
            if (_patient) _patient.SetActive(false);
            _phase = Phase.ToHospital;
            StoryEvents.Toast(_case.patient + " is aboard. Drive to " + hospitalName);
            return true;
        }

        public string HelpPrompt => _case == null ? null : (AmbulanceNearPatient() ? "Help " + _case.patient + " into the ambulance" : "Talk to " + _case.patient + " (bring the ambulance)");

        void Deliver()
        {
            float minutes = (Time.time - _started) / 60f;
            int bonus = minutes <= quickMinutes ? 40 : minutes <= quickMinutes * 2f ? 20 : 0;
            _served++;
            StoryEvents.Subtitle("Hospital nurse", $"We have {_case.patient}. Well done - {(bonus >= 40 ? "that was fast!" : "thank you.")}", 4f);
            // paid through Kindness: an ambulance run counts for the kindness streak and today's good deeds
            int paid = Gameplay.Kindness.RegisterDeed(Gameplay.Kindness.Ambulance, reputationReward + bonus, $"Patient delivered ({_served} today)", district);
            StoryEvents.Toast($"Patient delivered ({_served} today)  +{paid} reputation");
            int keep = reputationReward; reputationReward = 0;
            Complete(0);
            reputationReward = keep;
            _cooldown = pauseBetweenCalls;
        }

        protected override void OnEnd()
        {
            if (_patient) Destroy(_patient);
            foreach (var b in _bystanders) if (b) Destroy(b);
            _bystanders.Clear();
            _patient = null; _patientMarker = null;
        }
    }

}
