using UnityEditor;
using UnityEngine;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// Import settings for the game's own sounds (Assets/_Project/Audio/Resources/HoE_Audio, made by Tools/make_sfx.py
    /// and Tools/make_music.py): music and ambience beds stream from disk (long, looping), effects load decompressed
    /// (short, played often, no decoding cost), everything Vorbis-compressed in the build. The car radio's songs
    /// (Resources/HoE_Radio, made by Tools/make_radio.py) stream too.
    /// </summary>
    public class AudioImportRules : AssetPostprocessor
    {
        const string Folder = "Assets/_Project/Audio/";

        void OnPreprocessAudio()
        {
            if (!assetPath.StartsWith(Folder)) return;
            var ai = (AudioImporter)assetImporter;
            string file = System.IO.Path.GetFileNameWithoutExtension(assetPath);
            bool longClip = file.StartsWith("Music_") || file == "MenuTheme" || file.StartsWith("Amb_")
                            || assetPath.Contains("/HoE_Radio/");          // car radio songs: 2.5 min each, streamed
            var s = ai.defaultSampleSettings;
            s.loadType = longClip ? AudioClipLoadType.Streaming : AudioClipLoadType.DecompressOnLoad;
            s.compressionFormat = AudioCompressionFormat.Vorbis;
            s.quality = longClip ? 0.6f : 0.75f;
            s.preloadAudioData = !longClip;
            ai.defaultSampleSettings = s;
            ai.forceToMono = false;
            ai.loadInBackground = longClip;
        }
    }
}
