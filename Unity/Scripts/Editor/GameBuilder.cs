using System;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// Builds the game for Windows (64-bit) so it can be copied to another PC and played without Unity: a folder with
    /// HeroesOfEgypt.exe, its _Data folder and the Unity player files. The scenes are the ones ticked in Build Profiles
    /// (MainMenu first). Menu: Heroes of Egypt > Build for Windows; the CaptureBridge "build" request calls it too.
    /// </summary>
    public static class GameBuilder
    {
        public const string DefaultFolder = "../Builds/HeroesOfEgypt_Windows";

        [MenuItem("Heroes of Egypt/Build for Windows")]
        static void BuildFromMenu()
        {
            string log = BuildWindows(DefaultFolder);
            Debug.Log(log);
            EditorUtility.RevealInFinder(Path.GetFullPath(DefaultFolder));
        }

        /// <summary>Builds into <paramref name="folder"/> (relative to the Unity project, or absolute) and returns a short report.</summary>
        public static string BuildWindows(string folder)
        {
            var sb = new StringBuilder();
            string dir = Path.GetFullPath(string.IsNullOrEmpty(folder) ? DefaultFolder : folder);
            var scenes = EditorBuildSettings.scenes.Where(s => s.enabled && File.Exists(s.path)).Select(s => s.path).ToArray();
            if (scenes.Length == 0) return "BUILD FAILED: no scenes are ticked in Build Profiles";
            Directory.CreateDirectory(dir);
            sb.AppendLine("SCENES " + string.Join(", ", scenes));
            var opts = new BuildPlayerOptions
            {
                scenes = scenes,
                locationPathName = Path.Combine(dir, "HeroesOfEgypt.exe"),
                target = BuildTarget.StandaloneWindows64,
                targetGroup = BuildTargetGroup.Standalone,
                options = BuildOptions.None,
            };
            sb.Append(EnsureBootConfigs());
            var report = BuildPipeline.BuildPlayer(opts);
            if (report.summary.result != BuildResult.Succeeded && Mentions(report, "boot.config"))
            {
                // Unity 6.3 sometimes leaves boot.config out of its player data cache, and the last build step then fails.
                // Write the file with Unity's own API and build again; the data and shaders are cached, so this is quick.
                sb.AppendLine("RETRY after writing the missing boot.config");
                sb.Append(EnsureBootConfigs());
                report = BuildPipeline.BuildPlayer(opts);
            }
            var s = report.summary;
            if (s.result == BuildResult.Succeeded) sb.Append(MakeRadioFolder(dir));
            sb.AppendLine($"BUILD {s.result} in {s.totalTime.TotalMinutes:0.0} min, {s.totalSize / 1048576.0:0} MB, {s.totalErrors} errors, {s.totalWarnings} warnings -> {s.outputPath}");
            int n = 0;
            foreach (var step in report.steps)
                foreach (var m in step.messages)
                    if ((m.type == LogType.Error || m.type == LogType.Exception) && n++ < 40)
                        sb.AppendLine($"  {m.type} [{step.name}]: {m.content}");
            return sb.ToString();
        }

        /// <summary>The car radio's "My Music" station plays the songs in a Radio folder next to the exe (CarRadio.UserFolder):
        /// make the folder with a short note, so a player sees where their own songs go.</summary>
        static string MakeRadioFolder(string dir)
        {
            try
            {
                string radio = Path.Combine(dir, "Radio");
                Directory.CreateDirectory(radio);
                File.WriteAllText(Path.Combine(radio, "PUT YOUR SONGS HERE.txt"), string.Join("\r\n",
                    "Heroes of Egypt - car radio, station \"My Music\"",
                    "",
                    "Copy your own songs (.mp3, .ogg or .wav) into this folder, then start the game.",
                    "In any car, boat or helicopter press R until the radio card shows MY MUSIC",
                    "(Shift+R goes back; on a gamepad use the D-pad left / right).",
                    "The songs play in alphabetical order. The folder is read when the game starts,",
                    "so restart the game after adding songs.",
                    "") );
                return "RADIO folder ready: " + radio + "\n";
            }
            catch (Exception e) { return "RADIO folder not made: " + e.Message + "\n"; }
        }

        static bool Mentions(BuildReport report, string text) =>
            report.steps.Any(st => st.messages.Any(m => m.content != null && m.content.Contains(text)));

        /// <summary>Writes one boot.config: Unity's API first, then via a temp path without spaces, then a plain default file.</summary>
        static string WriteBootConfig(string boot)
        {
            string why = "";
            try { BuildPipeline.WriteBootConfig(boot, BuildTarget.StandaloneWindows64, BuildOptions.None); if (File.Exists(boot)) return "(Unity API)"; }
            catch (Exception e) { why += " api: " + FirstLine(e.Message); }
            string tmp = Path.Combine(Path.GetTempPath(), "hoe_boot.config");
            try
            {
                if (File.Exists(tmp)) File.Delete(tmp);
                BuildPipeline.WriteBootConfig(tmp, BuildTarget.StandaloneWindows64, BuildOptions.None);
                if (File.Exists(tmp)) { File.Copy(tmp, boot, true); return "(Unity API via temp)" + why; }
            }
            catch (Exception e) { why += " temp: " + FirstLine(e.Message); }
            // The same keys Unity writes for a release Windows player; anything missing falls back to the player's defaults.
            File.WriteAllText(boot, string.Join("\n", "gfx-enable-gfx-jobs=1", "gfx-enable-native-gfx-jobs=1", "wait-for-native-debugger=0", "hdr-display-enabled=0", "gc-max-time-slice=3") + "\n");
            return "(default file)" + why;
        }

        static string FirstLine(string s) => string.IsNullOrEmpty(s) ? "" : s.Split(new[] { '\r', '\n' })[0];

        /// <summary>Writes boot.config into each Windows player data cache folder that lacks one.</summary>
        static string EnsureBootConfigs()
        {
            var sb = new StringBuilder();
            string cache = Path.Combine(Directory.GetParent(Application.dataPath).FullName, "Library", "PlayerDataCache");
            if (!Directory.Exists(cache)) return "";
            foreach (var sub in Directory.GetDirectories(cache, "Win*"))
            {
                string data = Path.Combine(sub, "Data"), boot = Path.Combine(data, "boot.config");
                if (!Directory.Exists(data) || File.Exists(boot)) continue;
                sb.AppendLine("WROTE " + boot + " " + WriteBootConfig(boot));
            }
            return sb.ToString();
        }
    }
}
