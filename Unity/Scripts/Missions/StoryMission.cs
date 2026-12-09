using System;
using System.Collections;
using HeroesOfEgypt.AI;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// A story chapter's mission: a sequence of steps written as a coroutine (<see cref="Run"/>). Each step sets the HUD
    /// objective line and waypoint (<see cref="SetStep"/>). The StoryDirector begins it, waits for it to complete, then plays
    /// its <see cref="Outro"/> and moves the story on. Restarting the chapter resets it (<see cref="ResetScene"/>).
    /// </summary>
    public abstract class StoryMission : Mission
    {
        [Header("Story")]
        [Tooltip("Objects that exist only during this chapter (the Orientation welcome desk, the graduation panel table).")]
        public GameObject[] chapterOnlyObjects;
        [Header("Stars (finish = 1; under these times = 2 / 3)")]
        [Tooltip("Level time (seconds, pause not counted) for 2 stars. Both 0 = the level's default from StoryLevels.DefaultStarSeconds.")]
        public float twoStarSeconds = 0f;
        public float threeStarSeconds = 0f;

        /// <summary>1-3 stars for a finished level. Default: by time; levels with their own measure (no misses, all meals
        /// hot, the chase, the table ready) override it.</summary>
        public virtual int EvaluateStars(float seconds) => StarsByTime(seconds, twoStarSeconds, threeStarSeconds);

        /// <summary>3 stars at or under <paramref name="three"/>, 2 at or under <paramref name="two"/>, else 1 (both 0 = 3).</summary>
        protected static int StarsByTime(float seconds, float two, float three)
        {
            if (two <= 0f && three <= 0f) return 3;
            if (three > 0f && seconds <= three) return 3;
            if (two > 0f && seconds <= two) return 2;
            return 1;
        }

        /// <summary>Bonus points earned in the level so far (the hot meals, a flawless lantern...).</summary>
        protected int BonusSoFar => _bonus;

        string _step = "";
        Transform _target;
        int _bonus;

        public static event Action<StoryMission> StepChanged;

        static StoryMission _running;
        /// <summary>A level against the clock is on (the ambulance run, the storm, the meals, the chase): no street deeds
        /// pop up then.</summary>
        public static bool UrgentLevelActive => _running != null && _running.State == MissionState.Active && _running.Urgent;
        /// <summary>The story level being played right now, or null (free roam, a level's closing scene).</summary>
        public static StoryMission Running => _running != null && _running.State == MissionState.Active ? _running : null;
        /// <summary>True for the levels that run against the clock.</summary>
        protected virtual bool Urgent => false;

        public string Step => _step;
        public override string Objective => string.IsNullOrEmpty(_step) ? title : $"{title}: {_step}";
        public override Transform ObjectiveTarget => State == MissionState.Active ? _target : null;

        protected void SetStep(string text, Transform target = null)
        {
            _step = Story.StoryText.Mirror(text ?? "");
            _target = target;
            StepChanged?.Invoke(this);
        }

        /// <summary>Point the marker somewhere else without announcing a new step (the next item of a set).</summary>
        protected void SetTarget(Transform target) => _target = target;

        /// <summary>Update the text only (progress, countdown) without announcing a new step.</summary>
        protected void SetStepText(string text) => _step = Story.StoryText.Mirror(text ?? "");

        protected void AddBonus(int points) => _bonus += points;

        protected override void OnBegin()
        {
            _bonus = 0;
            _running = this;
            // every level starts with the heroes fit and well
            foreach (var h in StoryHeroes.All()) { var st = h ? h.GetComponent<Gameplay.HeroStats>() : null; if (st) st.SetHealth(100f); }
            World.DrivableCar.AnyWrecked -= OnAnyWrecked;
            World.DrivableCar.AnyWrecked += OnAnyWrecked;
            ResetScene();
            StartCoroutine(RunAndComplete());
        }

        void OnAnyWrecked(World.DrivableCar car) { if (State == MissionState.Active && car) OnVehicleWrecked(car); }

        /// <summary>A car broke down during this level (a crash, a fall off a flyover). The level decides: the
        /// ambulance shift cannot go on, Iftar Rush carries on with the meals on foot.</summary>
        protected virtual void OnVehicleWrecked(World.DrivableCar car) { }

        IEnumerator RunAndComplete()
        {
            yield return Run();
            if (State == MissionState.Active) Complete(_bonus);
        }

        protected override void OnEnd()
        {
            if (_running == this) _running = null;
            World.DrivableCar.AnyWrecked -= OnAnyWrecked;
            StopAllCoroutines();
            _target = null;
            StoryHeroes.LockAll(false);
            OnStop();
        }

        /// <summary>The chapter's steps. Returning ends the mission successfully.</summary>
        protected abstract IEnumerator Run();

        /// <summary>Put the chapter's people and props back to their starting state (also used before the fade-in).</summary>
        public virtual void ResetScene() { }

        /// <summary>Called when the mission ends or is reset (stop helpers, unlock).</summary>
        protected virtual void OnStop() { }

        /// <summary>Played by the StoryDirector after Complete, before the next chapter (lines, the sunset, the cannon).</summary>
        public virtual IEnumerator Outro() { yield break; }

        /// <summary>Called by the StoryDirector behind the black fade when the story leaves this chapter.</summary>
        public virtual void OnChapterExit() { }

        /// <summary>Called for chapters before the one being started from Chapter Select, so the world shows what was
        /// already done (the hara decorations stay up for the whole month).</summary>
        public virtual void ApplyCompletedState() { }

        /// <summary>Developer / presentation shortcut (F9): finish the chapter now.</summary>
        public void DebugSkip()
        {
            if (State != MissionState.Active) return;
            StopAllCoroutines();
            OnStop();
            Complete(_bonus);
        }

        // ---------------- step helpers ----------------

        protected static IEnumerator Wait(float seconds)
        {
            float t = 0f;
            while (t < seconds) { t += Time.deltaTime; yield return null; }
        }

        /// <summary>A subtitle line, then wait while it is read.</summary>
        protected static IEnumerator Say(string speaker, string line, float seconds = 4f)
        {
            StoryEvents.Subtitle(speaker, line, seconds);
            yield return Wait(seconds + 0.25f);
        }

        protected static IEnumerator Say(StoryNpc npc, string line, float seconds = 4f)
        {
            if (npc != null) npc.Wave();
            return Say(npc != null ? npc.DisplayName : "", line, seconds);
        }

        protected static string Nour => StoryHeroes.NourSpeaker;

        /// <summary>Wait until a hero opens a conversation with the character (and, optionally, closes it again).</summary>
        protected static IEnumerator WaitTalk(StoryNpc npc, bool untilClosed = true, float closeTimeout = 25f)
        {
            if (npc == null) yield break;
            int before = npc.TalkCount;
            while (npc != null && npc.TalkCount == before) yield return null;
            if (!untilClosed) yield break;
            yield return null;
            float t = 0f;
            while (DialogueUI.IsOpen && t < closeTimeout) { t += Time.deltaTime; yield return null; }
        }

        protected static IEnumerator WaitUsed(StoryInteractable thing)
        {
            if (thing == null) yield break;
            int before = thing.UseCount;
            while (thing != null && thing.UseCount == before) yield return null;
        }

        protected static IEnumerator WaitHeroNear(Vector3 p, float radius)
        {
            while (!StoryHeroes.AnyWithin(p, radius)) yield return null;
        }

        protected static IEnumerator WaitDialogueClosed(float timeout = 30f)
        {
            float t = 0f;
            while (DialogueUI.IsOpen && t < timeout) { t += Time.deltaTime; yield return null; }
        }

        /// <summary>Fade to black, do something (teleport, switch an interior on), fade back in.</summary>
        protected static IEnumerator FadeAround(Action whileBlack, float fade = 0.5f, float hold = 0.35f)
        {
            StoryEvents.Fade(1f, fade);
            yield return Wait(fade + 0.05f);
            whileBlack?.Invoke();
            yield return Wait(hold);
            StoryEvents.Fade(0f, fade + 0.2f);
        }

        protected static void Place(HeroController h, Transform spot)
        {
            if (h != null && spot != null) StoryHeroes.Place(h, spot.position, spot.rotation);
        }

        protected static void SetActive(GameObject go, bool on) { if (go != null && go.activeSelf != on) go.SetActive(on); }

        /// <summary>A level (re)starts: everyone out of the car, the car stopped and back on its spot.</summary>
        protected static void ParkVehicle(World.DrivableCar car, Transform spot)
        {
            if (car == null) return;
            foreach (var h in StoryHeroes.All()) if (h.CurrentVehicle == car) h.ExitVehicle();
            car.StopDead();                              // otherwise it would roll on from the spot
            car.Repair();                                // a level (re)starts with the car as good as new
            if (spot == null) return;
            car.transform.SetPositionAndRotation(spot.position, spot.rotation);
            var rb = car.GetComponent<Rigidbody>();
            if (rb) { rb.position = spot.position; rb.rotation = spot.rotation; }
            Physics.SyncTransforms();
        }

        /// <summary>Weather for a level (rain, a sandstorm), and back to what it was when the story leaves the level.</summary>
        protected sealed class WeatherHold
        {
            bool _held, _auto;
            Core.Weather _before;

            public void Set(Core.Weather w)
            {
                var ws = Core.WeatherSystem.Instance;
                if (ws == null) return;
                if (!_held) { _held = true; _before = ws.weather; _auto = ws.autoChange; }
                ws.autoChange = false;
                if (ws.weather != w) ws.SetWeather(w, true);
            }

            public void Restore()
            {
                var ws = Core.WeatherSystem.Instance;
                if (!_held || ws == null) { _held = false; return; }
                _held = false;
                ws.autoChange = _auto;
                if (ws.weather != _before) ws.SetWeather(_before, true);
            }
        }

        /// <summary>True when the StoryDirector is starting this same level again (a restart after failing).</summary>
        protected bool RestartingThisLevel
        {
            get
            {
                var d = StoryDirector.Instance;
                return d != null && d.Setup(d.CurrentChapter)?.mission == this;
            }
        }
    }
}
