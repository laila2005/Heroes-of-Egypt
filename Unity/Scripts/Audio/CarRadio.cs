using System.Collections;
using System.Collections.Generic;
using System.IO;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;

namespace HeroesOfEgypt.Audio
{
    /// <summary>
    /// The car radio: plays while a hero sits in any vehicle. R (keyboard) or D-pad right/left (gamepad) changes the
    /// station; the last one is the "off" position. The stations are original tracks from Resources/HoE_Radio (made by
    /// Tools/make_radio.py) plus "My Music": any .mp3 / .ogg / .wav the player drops into the Radio folder next to the
    /// game's .exe (in the editor: the Radio folder next to Assets). Like a real radio, a station keeps "playing" while
    /// you listen to another one, so tuning back lands mid-song. The world music fades out while the radio plays, and
    /// the radio ducks under dialogue. The HUD shows the station for a few seconds after every change (Now/Changed).
    /// </summary>
    public class CarRadio : MonoBehaviour
    {
        public class Track { public string title, titleAr, path; public AudioClip clip; public bool loading; }

        public class Station
        {
            public string id, name, nameAr, freq;
            public readonly List<Track> tracks = new List<Track>();
            public bool user;
            public float seed;
            public int userNext;
        }

        public static CarRadio Instance { get; private set; }

        /// <summary>0..1: how much the radio has taken over from the world music (GameAudio fades its music by this).</summary>
        public static float MusicTakeover => Instance ? Instance._level : 0f;

        /// <summary>Raised when the station or the song changes, or the radio is switched on (for the HUD).</summary>
        public static event System.Action Changed;

        public readonly List<Station> Stations = new List<Station>();
        public int Current { get; private set; } = -1;            // -1 = off
        public bool On => Current >= 0 && Current < Stations.Count;
        public bool Audible => _wantOn && On;
        public Station CurrentStation => On ? Stations[Current] : null;
        public Track CurrentTrack { get; private set; }

        const string KStation = "HoE_Radio_Station";
        const float Volume = 0.5f;
        static readonly string[] UserExtensions = { ".mp3", ".ogg", ".wav" };

        AudioSource _src, _static;
        float _level, _duckUntil, _duck = 1f;
        bool _wantOn, _started;
        Coroutine _load;
        int _trackIndex;

        // ------------------------------------------------------------------ setup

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
            if (s.name == GameScenes.MainMenu || Instance) return;
            new GameObject("_CarRadio").AddComponent<CarRadio>();
        }

        void Awake()
        {
            Instance = this;
            _src = gameObject.AddComponent<AudioSource>();
            _src.playOnAwake = false; _src.loop = false; _src.spatialBlend = 0f; _src.priority = 0; _src.volume = 0f;
            _static = gameObject.AddComponent<AudioSource>();
            _static.playOnAwake = false; _static.loop = false; _static.spatialBlend = 0f; _static.priority = 1;
            _static.clip = MakeStatic();
            BuildStations();
            // first time: Masr Pop; afterwards the station the player left it on (or off)
            int saved = PlayerPrefs.GetInt(KStation, 1);
            Current = saved >= 0 && saved < Stations.Count ? saved : (saved < 0 ? -1 : 0);
            StoryEvents.SubtitleRequested += OnSubtitle;
        }

        void OnDestroy()
        {
            StoryEvents.SubtitleRequested -= OnSubtitle;
            if (Instance == this) Instance = null;
        }

        void OnSubtitle(string speaker, string line, float seconds) => _duckUntil = Mathf.Max(_duckUntil, Time.unscaledTime + seconds + 0.4f);

        void BuildStations()
        {
            Add("Mahragan", "Mahragan FM", "مهرجان إف إم", "98.6",
                ("Mahragan El-Hara", "مهرجان الحارة"), ("Downtown Drop", "وسط البلد"), ("Tok Tok Turbo", "توك توك"), ("Mawlid Lights", "أنوار المولد"));
            Add("MasrPop", "Masr Pop", "مصر بوب", "101.3",
                ("Leil El-Qahira", "ليل القاهرة"), ("Ya Nile", "يا نيل"), ("Corniche", "الكورنيش"), ("Sahbi", "صاحبي"));
            Add("Tarab", "Tarab Classics", "طرب", "89.1",
                ("Fanous", "فانوس"), ("Sahra fi El-Hussein", "سهرة في الحسين"), ("Ya Qamar", "يا قمر"), ("Khan El-Khalili", "خان الخليلي"));
            Add("LeilLofi", "Leil Lo-Fi", "ليل لو-فاي", "94.7",
                ("Sohour Drive", "مشوار السحور"), ("Mokattam Lights", "أنوار المقطم"), ("Rainy Tahrir", "مطر في التحرير"), ("Felucca", "فلوكة"));
            AddUserStation();
        }

        void Add(string id, string name, string nameAr, string freq, params (string en, string ar)[] titles)
        {
            var st = new Station { id = id, name = name, nameAr = nameAr, freq = freq, seed = Mathf.Abs(id.GetHashCode() % 997) * 7.3f };
            for (int i = 1; i <= 12; i++)
            {
                var clip = Resources.Load<AudioClip>("HoE_Radio/" + id + "_" + i);
                if (clip == null) break;
                var t = i - 1 < titles.Length ? titles[i - 1] : (name + " " + i, "");
                st.tracks.Add(new Track { title = t.Item1, titleAr = t.Item2, clip = clip });
            }
            if (st.tracks.Count > 0) Stations.Add(st);
        }

        /// <summary>The Radio folder next to the game: HeroesOfEgypt.exe's folder in a build, the Unity project folder in the editor.</summary>
        public static string UserFolder => Path.Combine(Path.GetDirectoryName(Application.dataPath) ?? ".", "Radio");

        void AddUserStation()
        {
            var st = new Station { id = "User", name = "My Music", nameAr = "أغانيّ", freq = "Radio folder", user = true };
            try
            {
                if (Directory.Exists(UserFolder))
                {
                    var files = new List<string>();
                    foreach (var f in Directory.GetFiles(UserFolder))
                        if (System.Array.IndexOf(UserExtensions, Path.GetExtension(f).ToLowerInvariant()) >= 0) files.Add(f);
                    files.Sort(System.StringComparer.OrdinalIgnoreCase);
                    foreach (var f in files) st.tracks.Add(new Track { title = Path.GetFileNameWithoutExtension(f), titleAr = "", path = f });
                }
            }
            catch (System.Exception e) { Debug.LogWarning("[HoE Radio] could not read " + UserFolder + ": " + e.Message); }
            if (st.tracks.Count > 0) Stations.Add(st);
            Debug.Log($"[HoE Radio] {Stations.Count} stations ({(st.tracks.Count > 0 ? st.tracks.Count + " of your songs" : "no songs in " + UserFolder)})");
        }

        // ------------------------------------------------------------------ controls

        /// <summary>Next (+1) or previous (-1) station; after the last station comes "off", then the first one again.</summary>
        public void Step(int dir)
        {
            if (Stations.Count == 0) { StoryEvents.Toast("No radio stations found"); return; }
            int n = Stations.Count + 1;                       // the stations + the "off" position
            int pos = On ? Current : Stations.Count;
            pos = ((pos + dir) % n + n) % n;
            Current = pos == Stations.Count ? -1 : pos;
            PlayerPrefs.SetInt(KStation, Current);
            if (_wantOn) { _static.volume = 0.22f * GameSettings.MusicVolume; _static.Play(); }
            Tune();
        }

        /// <summary>Plays the current station at the point its "broadcast" has reached.</summary>
        void Tune()
        {
            if (_load != null) { StopCoroutine(_load); _load = null; }
            _src.Stop();
            CurrentTrack = null;
            _started = false;
            var st = CurrentStation;
            if (st == null || !_wantOn) { Changed?.Invoke(); return; }

            if (st.user) { _load = StartCoroutine(PlayUser(st, st.userNext)); return; }

            float total = 0f;
            foreach (var t in st.tracks) total += t.clip.length;
            double clock = (Time.unscaledTimeAsDouble + st.seed) % Mathf.Max(1f, total);
            int i = 0;
            while (i < st.tracks.Count - 1 && clock >= st.tracks[i].clip.length) { clock -= st.tracks[i].clip.length; i++; }
            Play(st, i, (float)clock);
        }

        void Play(Station st, int index, float at)
        {
            _trackIndex = index;
            var t = st.tracks[index];
            CurrentTrack = t;
            _src.clip = t.clip;
            _src.time = Mathf.Clamp(at, 0f, Mathf.Max(0f, t.clip.length - 1f));
            _src.Play();
            _started = true;
            Changed?.Invoke();
        }

        IEnumerator PlayUser(Station st, int index)
        {
            index = st.tracks.Count == 0 ? 0 : index % st.tracks.Count;
            st.userNext = index + 1;
            var t = st.tracks[index];
            if (t.clip == null)
            {
                string ext = Path.GetExtension(t.path).ToLowerInvariant();
                var type = ext == ".mp3" ? AudioType.MPEG : ext == ".ogg" ? AudioType.OGGVORBIS : AudioType.WAV;
                using (var req = UnityWebRequestMultimedia.GetAudioClip(new System.Uri(t.path).AbsoluteUri, type))
                {
                    ((DownloadHandlerAudioClip)req.downloadHandler).streamAudio = true;
                    yield return req.SendWebRequest();
                    if (req.result != UnityWebRequest.Result.Success)
                    {
                        Debug.LogWarning($"[HoE Radio] could not play {t.path}: {req.error}");
                        _load = null;
                        if (st.tracks.Count > 1) _load = StartCoroutine(PlayUser(st, index + 1));
                        yield break;
                    }
                    t.clip = DownloadHandlerAudioClip.GetContent(req);
                    if (t.clip) t.clip.name = t.title;
                }
            }
            _load = null;
            if (t.clip && CurrentStation == st && _wantOn) Play(st, index, 0f);
        }

        // ------------------------------------------------------------------ per frame

        static bool AnyHeroInVehicle()
        {
            foreach (var h in StoryHeroes.All()) if (h && h.CurrentVehicle != null) return true;
            return false;
        }

        void Update()
        {
            bool want = AnyHeroInVehicle();
            if (want != _wantOn)
            {
                _wantOn = want;
                if (want) Tune();                                  // getting in: the station "is on air", join it
            }

            // the song ended: the next one on this station
            if (_wantOn && _started && On && !_src.isPlaying && _src.timeSamples == 0 && !AudioListener.pause && _load == null)
            {
                var st = CurrentStation;
                _started = false;
                if (st.user) _load = StartCoroutine(PlayUser(st, st.userNext));
                else Play(st, (_trackIndex + 1) % st.tracks.Count, 0f);
            }

            float dt = Time.unscaledDeltaTime;
            float target = _wantOn && On && _src.clip ? 1f : 0f;
            _level = Mathf.MoveTowards(_level, target, dt * (target > _level ? 1.2f : 2.5f));
            _duck = Mathf.MoveTowards(_duck, Time.unscaledTime < _duckUntil ? 0.35f : 1f, dt * 1.2f);
            _src.volume = Volume * GameSettings.MusicVolume * _level * _duck;
            if (_level <= 0.001f && !_wantOn && _src.isPlaying) { _src.Stop(); _started = false; }
        }

        /// <summary>0.4 s of band-passed radio hiss for the moment between stations.</summary>
        static AudioClip MakeStatic()
        {
            const int rate = 22050; int n = (int)(rate * 0.4f);
            var d = new float[n];
            var rng = new System.Random(7);
            float lp = 0f, hp = 0f, prev = 0f;
            for (int i = 0; i < n; i++)
            {
                float w = (float)(rng.NextDouble() * 2.0 - 1.0);
                lp += (w - lp) * 0.35f;                            // soften the top
                hp = 0.97f * (hp + lp - prev); prev = lp;           // and the bottom
                float env = Mathf.Min(1f, i / (rate * 0.02f)) * Mathf.Min(1f, (n - i) / (rate * 0.12f));
                float crackle = rng.NextDouble() < 0.002 ? (float)(rng.NextDouble() - 0.5) * 1.5f : 0f;
                d[i] = (hp * 0.8f + crackle) * env;
            }
            var c = AudioClip.Create("RadioStatic", n, 1, rate, false);
            c.SetData(d, 0);
            return c;
        }
    }
}
