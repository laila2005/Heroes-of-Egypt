using System.Collections.Generic;
using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// ===== AUDIO HOOKS =====  The game's own clips live in Assets/_Project/Audio/Resources/HoE_Audio (made by
    /// Tools/make_sfx.py and Tools/make_music.py; the world's music, ambience, engines and footsteps are in Scripts/Audio).
    /// A clip of the same name in any Resources folder
    /// with these names (e.g. Assets/_Project/Audio/Resources/HoE_Audio/MenuTheme.ogg) and they play automatically:
    ///   HoE_Audio/MenuTheme     main-menu music, looped (GAME_PLAN 5.5: "Hena Masr" or a classic Ramadan song - credit it)
    ///   HoE_Audio/UiMove        selection moved          HoE_Audio/UiSelect   button pressed      HoE_Audio/UiBack  back / cancel
    ///   HoE_Audio/ChapterCard   chapter title card sting HoE_Audio/Toast      notification         HoE_Audio/MissionComplete
    ///   HoE_Audio/Adhan         Maghrib call to prayer in Ramadan (GameClock.onMaghrib) - use a licensed recording
    ///   HoE_Audio/IftarCannon   the Iftar cannon (IftarCannon.onIftar)
    /// Other code can also call UiAudio.Play(id) / PlayMusic(id) / StopMusic().
    /// </summary>
    public static class UiAudio
    {
        public const string MenuTheme = "MenuTheme", Move = "UiMove", Select = "UiSelect", Back = "UiBack",
                            ChapterCard = "ChapterCard", Toast = "Toast", MissionComplete = "MissionComplete",
                            Adhan = "Adhan", IftarCannon = "IftarCannon",
                            Reward = "Reward", Pickup = "Pickup", Lantern = "Lantern", RankUp = "RankUp", Offer = "Offer", Tick = "Tick";

        static readonly Dictionary<string, AudioClip> Clips = new Dictionary<string, AudioClip>();
        static AudioSource _sfx, _music;
        static float _lastMove;

        static AudioClip Clip(string id)
        {
            // a real clip in Resources/HoE_Audio wins; otherwise a sound made in code (UiSynth) where one makes sense
            if (!Clips.TryGetValue(id, out var c)) Clips[id] = c = Resources.Load<AudioClip>("HoE_Audio/" + id) ?? UiSynth.Make(id);
            return c;
        }

        static void EnsureSources()
        {
            if (_sfx) return;
            var host = UiServices.Instance ? UiServices.Instance.gameObject : null;
            if (!host) return;
            _sfx = host.AddComponent<AudioSource>();
            _sfx.playOnAwake = false; _sfx.ignoreListenerPause = true; _sfx.spatialBlend = 0f;
            _music = host.AddComponent<AudioSource>();
            _music.playOnAwake = false; _music.loop = true; _music.ignoreListenerPause = true; _music.spatialBlend = 0f; _music.volume = 0.6f * GameSettings.MusicVolume;
        }

        public static void Play(string id, float volume = 1f)
        {
            var c = Clip(id);
            if (!c) return;                                   // hook: no clip provided yet
            if (id == Move) { if (Time.unscaledTime - _lastMove < 0.05f) return; _lastMove = Time.unscaledTime; }
            EnsureSources();
            if (_sfx) _sfx.PlayOneShot(c, volume);
        }

        public static void PlayMusic(string id)
        {
            var c = Clip(id);
            if (!c) return;                                   // hook: no music provided yet
            EnsureSources();
            if (!_music || (_music.clip == c && _music.isPlaying)) return;
            _music.clip = c; _music.Play();
        }

        public static void StopMusic() { if (_music) _music.Stop(); }

        public static void RefreshMusicVolume() { if (_music) _music.volume = 0.6f * GameSettings.MusicVolume; }

        /// <summary>Make (or load) a clip ahead of time, so its first use does not stutter.</summary>
        public static void Prewarm(string id) => Clip(id);
    }
}
