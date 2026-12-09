using HeroesOfEgypt.Core;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HeroesOfEgypt.Audio
{
    /// <summary>
    /// The world's sound director (made automatically in every game scene, not on the title screen):
    ///   * music that follows the game: calm Cairo by day, festive Ramadan nights after Maghrib, an urgent theme while a
    ///     race-against-time level runs (Iftar Rush, the ambulance calls, the sandstorm rescue, the air ambulance, the
    ///     pickpocket chase), the main theme for the graduation finale; cross-fades between them
    ///   * an ambience bed: city by day, Ramadan night crowds, the desert road, the khamaseen wind, rain; muffled while
    ///     the player sits in a closed vehicle
    ///   * a sting when a level is completed or failed; the music ducks under dialogue
    /// Volumes follow the Settings page (master and music).
    /// </summary>
    public class GameAudio : MonoBehaviour
    {
        public static GameAudio Instance { get; private set; }

        const float MusicBase = 0.42f, AmbienceBase = 0.30f, Fade = 2.5f;   // the ambience sits under the music (it was louder and read as rushing air)

        readonly AudioSource[] _music = new AudioSource[2];
        readonly AudioSource[] _amb = new AudioSource[2];
        AudioLowPassFilter[] _ambLp = new AudioLowPassFilter[2];
        int _m, _a;
        string _musicId, _ambId;
        float _duckUntil, _duck = 1f, _nextThink, _nextThiefScan;
        StoryThief[] _thieves = new StoryThief[0];
        AudioListener _listener;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            SceneManager.sceneLoaded -= OnSceneLoaded;
            SceneManager.sceneLoaded += OnSceneLoaded;
            Ensure(SceneManager.GetActiveScene());
        }

        static void OnSceneLoaded(Scene s, LoadSceneMode mode) { if (mode == LoadSceneMode.Single) Ensure(s); }

        static void Ensure(Scene s)
        {
            if (s.name == GameScenes.MainMenu) return;       // the title screen plays its own theme (UiAudio)
            if (Instance) return;
            new GameObject("_GameAudio").AddComponent<GameAudio>();
        }

        void Awake()
        {
            Instance = this;
            for (int i = 0; i < 2; i++)
            {
                _music[i] = Make2D(true);
                _amb[i] = Make2D(true);
                _ambLp[i] = _amb[i].gameObject.AddComponent<AudioLowPassFilter>();
                _ambLp[i].cutoffFrequency = 22000f;
            }
            Mission.AnyStateChanged += OnMission;
            StoryEvents.SubtitleRequested += OnSubtitle;
            GameSettings.Changed += ApplyVolumes;
        }

        void OnDestroy()
        {
            Mission.AnyStateChanged -= OnMission;
            StoryEvents.SubtitleRequested -= OnSubtitle;
            GameSettings.Changed -= ApplyVolumes;
            if (Instance == this) Instance = null;
        }

        AudioSource Make2D(bool loop)
        {
            // each source on its own child so a low-pass filter affects only that source
            var go = new GameObject("Src");
            go.transform.SetParent(transform, false);
            var s = go.AddComponent<AudioSource>();
            s.playOnAwake = false; s.loop = loop; s.spatialBlend = 0f; s.volume = 0f; s.priority = 0;
            return s;
        }

        void OnSubtitle(string speaker, string line, float seconds) => _duckUntil = Mathf.Max(_duckUntil, Time.unscaledTime + seconds + 0.4f);

        void OnMission(Mission m)
        {
            if (!(m is StoryMission) && !(m is AmbulanceCallMission)) return;
            if (m.State == MissionState.Completed) { UiAudio.Play(UiAudio.MissionComplete); _duckUntil = Time.unscaledTime + 3.2f; }
            else if (m.State == MissionState.Failed) { UiAudio.Play("MissionFailed"); _duckUntil = Time.unscaledTime + 2.4f; }
            _nextThink = 0f;
        }

        void ApplyVolumes() { }    // volumes are applied every frame from the settings

        // ------------------------------------------------------------------ what should play

        static bool IsNight
        {
            get
            {
                var c = GameClock.Instance;
                if (!c) return false;
                float h = c.Hour;
                return h >= c.Today.Maghrib - 0.05f || h < c.Today.Sunrise;
            }
        }

        bool UrgentLevelRunning()
        {
            foreach (var m in MissionManager.Active)
            {
                if (m is IftarRushMission || m is AmbulanceShiftMission || m is AmbulanceCallMission || m is KhamaseenRescueMission || m is AirAmbulanceMission)
                    return true;
                if (m is PickpocketMission)
                {
                    if (Time.unscaledTime > _nextThiefScan)
                    {
                        _thieves = FindObjectsByType<StoryThief>(FindObjectsSortMode.None);
                        _nextThiefScan = Time.unscaledTime + 4f;
                    }
                    foreach (var t in _thieves) if (t && (t.Current == StoryThief.State.Fleeing || t.Current == StoryThief.State.Running)) return true;
                }
            }
            return false;
        }

        string WantMusic()
        {
            if (UrgentLevelRunning()) return "Music_Rush";
            if (StoryProgress.Current == StoryChapter.Graduation) return "MenuTheme";
            return IsNight ? "Music_Night" : "Music_Day";
        }

        Vector3 ListenerPos
        {
            get
            {
                if (!_listener || !_listener.isActiveAndEnabled) _listener = FindAnyObjectByType<AudioListener>();
                return _listener ? _listener.transform.position : Vector3.zero;
            }
        }

        string WantAmbience()
        {
            var w = WeatherSystem.Instance ? WeatherSystem.Instance.weather : Weather.Clear;
            if (w == Weather.Khamaseen) return "Amb_Storm";
            if (w == Weather.Rain) return "Amb_Rain";
            var p = ListenerPos; p.y = 0f;
            if (p.magnitude > 6000f) return "Amb_Desert";      // out of the city: the desert road, SUTech
            return IsNight ? "Amb_CityNight" : "Amb_CityDay";
        }

        /// <summary>The player (player 1) sits in a car, bus or helicopter cabin: outside sounds are muffled.</summary>
        static bool InsideCabin()
        {
            var heroes = StoryHeroes.All();
            if (heroes.Count == 0 || heroes[0] == null) return false;
            var v = heroes[0].CurrentVehicle;
            return v != null && !v.IsBoat && !v.openTop;
        }

        // ------------------------------------------------------------------ mixing

        void Update()
        {
            float now = Time.unscaledTime;
            if (now >= _nextThink)
            {
                _nextThink = now + 1f;
                Switch(_music, ref _m, ref _musicId, WantMusic(), false);
                Switch(_amb, ref _a, ref _ambId, WantAmbience(), true);
            }

            float dt = Time.unscaledDeltaTime;
            _duck = Mathf.MoveTowards(_duck, now < _duckUntil ? 0.5f : 1f, dt * 0.8f);
            float musicVol = MusicBase * GameSettings.MusicVolume * _duck * (1f - CarRadio.MusicTakeover);   // the car radio replaces the score
            bool cabin = InsideCabin();
            float ambVol = AmbienceBase * (cabin ? 0.55f : 1f);
            for (int i = 0; i < 2; i++)
            {
                var ms = _music[i];
                float mt = i == _m && ms.clip ? musicVol : 0f;
                ms.volume = Mathf.MoveTowards(ms.volume, mt, dt / Fade * Mathf.Max(musicVol, 0.05f) * 1.5f);
                if (ms.volume <= 0.0001f && i != _m && ms.isPlaying) ms.Stop();

                var a = _amb[i];
                float at = i == _a && a.clip ? ambVol : 0f;
                a.volume = Mathf.MoveTowards(a.volume, at, dt / Fade * 0.8f);
                if (a.volume <= 0.0001f && i != _a && a.isPlaying) a.Stop();
                _ambLp[i].cutoffFrequency = Mathf.MoveTowards(_ambLp[i].cutoffFrequency, cabin ? 1100f : 22000f, dt * 30000f);
            }
        }

        static void Switch(AudioSource[] pair, ref int cur, ref string curId, string want, bool randomStart)
        {
            if (want == curId) return;
            var clip = SoundBank.Get(want);
            if (clip == null) return;                    // keep what plays until the clip exists
            curId = want;
            cur = 1 - cur;
            var s = pair[cur];
            s.clip = clip;
            s.volume = 0f;
            s.time = randomStart ? Random.Range(0f, clip.length * 0.9f) : 0f;
            s.Play();
        }
    }
}
