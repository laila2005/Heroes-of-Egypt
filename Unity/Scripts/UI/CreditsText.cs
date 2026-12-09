using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEngine;

namespace HeroesOfEgypt.UI
{
    public enum CreditKind { Title, Heading, Sub, Body, Small, Space }

    public struct CreditLine
    {
        public CreditKind Kind;
        public string Text;      // ready to display (Arabic already shaped; may contain rich-text tags)
        public CreditLine(CreditKind k, string t) { Kind = k; Text = t; }
    }

    /// <summary>
    /// The credits screen text. The asset credit files (Assets/_Project/ThirdParty/CREDITS.md and
    /// Assets/_Project/Art/CREDITS_Sketchfab.md) are copied by the editor (UiBuilder, and before every player build)
    /// into the TextAsset Resources/HoE_Credits, so they also work in a build; in the editor the live files are read.
    /// Optional: a Resources text asset "HoE_Team" (one "Role - Name" per line) adds a Team section.
    /// </summary>
    public static class CreditsText
    {
        public const string ResourceName = "HoE_Credits";
        public const string FileMarker = "@@FILE ";
        public static readonly string[] SourceFiles = { "_Project/ThirdParty/CREDITS.md", "_Project/Art/CREDITS_Sketchfab.md" };
        public const string OsmLine = "Map data © OpenStreetMap contributors (ODbL)";

        /// <summary>The raw credit files joined with "@@FILE name" lines (what the editor writes into Resources).</summary>
        public static string Combine(IEnumerable<(string name, string text)> files) =>
            string.Join("\n", files.Select(f => FileMarker + f.name + "\n" + f.text));

        static string LoadRaw()
        {
#if UNITY_EDITOR
            var live = new List<(string, string)>();
            foreach (var rel in SourceFiles)
            {
                var p = Path.Combine(Application.dataPath, rel);
                if (File.Exists(p)) live.Add((rel, File.ReadAllText(p)));
            }
            if (live.Count > 0) return Combine(live);
#endif
            var ta = Resources.Load<TextAsset>(ResourceName);
            return ta ? ta.text : "";
        }

        public static List<CreditLine> Build(UiPalette pal)
        {
            var o = new List<CreditLine>();
            string muted = UiTheme.ToHex(pal.TextMuted), accent = UiTheme.ToHex(pal.Accent);
            o.Add(new CreditLine(CreditKind.Title, "Heroes of Egypt"));
            o.Add(new CreditLine(CreditKind.Title, ArabicShaper.Fix("أبطال مصر")));
            o.Add(new CreditLine(CreditKind.Body, "Ramadan Nights in Cairo — a college project at ElSewedy University of Technology (SUTech)"));
            o.Add(new CreditLine(CreditKind.Space, ""));

            var team = Resources.Load<TextAsset>("HoE_Team");
            if (team && !string.IsNullOrWhiteSpace(team.text))
            {
                o.Add(new CreditLine(CreditKind.Heading, "Team"));
                foreach (var l in team.text.Split('\n').Select(x => x.Trim()).Where(x => x.Length > 0))
                    o.Add(new CreditLine(CreditKind.Body, ArabicShaper.Fix(l)));
                o.Add(new CreditLine(CreditKind.Space, ""));
            }

            o.Add(new CreditLine(CreditKind.Heading, "Map data"));
            o.Add(new CreditLine(CreditKind.Body, "<b>" + OsmLine + "</b>"));
            o.Add(new CreditLine(CreditKind.Small, $"<color={muted}>openstreetmap.org/copyright — street layout of Downtown and Islamic Cairo</color>"));
            o.Add(new CreditLine(CreditKind.Space, ""));
            o.Add(new CreditLine(CreditKind.Heading, "Built with"));
            o.Add(new CreditLine(CreditKind.Body, "Unity 6 · Universal Render Pipeline · Input System · glTFast · Blender"));
            o.Add(new CreditLine(CreditKind.Space, ""));

            string raw = LoadRaw();
            if (string.IsNullOrEmpty(raw))
                o.Add(new CreditLine(CreditKind.Small, $"<color={muted}>(Asset credit files not found: run Heroes of Egypt > Build Main Menu Scene once in the editor.)</color>"));
            else
                foreach (var (name, text) in Split(raw)) ParseFile(name, text, o, muted, accent);

            o.Add(new CreditLine(CreditKind.Space, ""));
            o.Add(new CreditLine(CreditKind.Heading, "Thank you for playing!"));
            o.Add(new CreditLine(CreditKind.Title, ArabicShaper.Fix("شكراً على اللعب — رمضان كريم")));
            return o;
        }

        static IEnumerable<(string, string)> Split(string raw)
        {
            string name = "", body = "";
            var sb = new System.Text.StringBuilder();
            foreach (var line in raw.Replace("\r", "").Split('\n'))
            {
                if (line.StartsWith(FileMarker))
                {
                    if (sb.Length > 0 || name.Length > 0) yield return (name, sb.ToString());
                    name = line.Substring(FileMarker.Length).Trim(); sb.Clear();
                    continue;
                }
                sb.Append(line).Append('\n');
            }
            body = sb.ToString();
            if (body.Trim().Length > 0) yield return (name, body);
        }

        static readonly Regex Url = new Regex(@"\s*\(https?://[^)]*\)");
        static string Clean(string s) => s.Replace("**", "").Replace("`", "").Replace("*", "").Trim();

        static void ParseFile(string name, string text, List<CreditLine> o, string muted, string accent)
        {
            bool sketchfab = name.ToLowerInvariant().Contains("sketchfab");
            o.Add(new CreditLine(CreditKind.Heading, sketchfab ? "3D models from Sketchfab" : "Third-party assets (CC0 / public domain)"));
            o.Add(new CreditLine(CreditKind.Small, sketchfab
                ? $"<color={muted}>Each model is used under the licence shown next to it, with thanks to its author.</color>"
                : $"<color={muted}>Every asset below is CC0 1.0 — no attribution required, but we credit the creators with thanks.</color>"));

            var lines = text.Replace("\r", "").Split('\n');
            var rows = new List<string>();
            int authorCol = -1;
            string entryTitle = null, entryAuthor = null, entrySource = null, entryLicence = null;

            void FlushRows()
            {
                if (rows.Count > 0) o.Add(new CreditLine(CreditKind.Body, string.Join("   ·   ", rows)));
                rows.Clear();
            }
            void FlushEntry()
            {
                if (entryTitle == null) return;
                string line = "<b>" + ArabicShaper.Fix(entryTitle) + "</b>";
                if (!string.IsNullOrEmpty(entryAuthor)) line += "  —  " + ArabicShaper.Fix(entryAuthor);
                if (!string.IsNullOrEmpty(entryLicence)) line += $"  <color={accent}>{entryLicence}</color>";
                o.Add(new CreditLine(CreditKind.Body, line));
                if (!string.IsNullOrEmpty(entrySource)) o.Add(new CreditLine(CreditKind.Small, $"<color={muted}>{entrySource}</color>"));
                entryTitle = entryAuthor = entrySource = entryLicence = null;
            }

            for (int i = 0; i < lines.Length; i++)
            {
                string l = lines[i].Trim();
                if (l.Length == 0) continue;
                if (l.StartsWith("# ")) continue;                                    // file title: replaced by our heading
                if (l.StartsWith("## "))
                {
                    FlushRows(); FlushEntry(); authorCol = -1;
                    string h = Clean(l.Substring(3));
                    if (sketchfab) entryTitle = h;
                    else o.Add(new CreditLine(CreditKind.Sub, ArabicShaper.Fix(h)));
                    continue;
                }
                if (l.StartsWith("|"))
                {
                    var cells = l.Trim('|').Split('|').Select(c => Clean(c)).ToArray();
                    if (cells.All(c => c.Length == 0 || c.Trim('-', ':').Length == 0)) continue;          // |---|---|
                    bool header = i + 1 < lines.Length && lines[i + 1].Trim().StartsWith("|-");
                    if (header) { authorCol = System.Array.FindIndex(cells, c => c.ToLowerInvariant().StartsWith("author")); continue; }
                    if (cells.Length == 0 || cells[0].Length == 0) continue;
                    string entry = ArabicShaper.Fix(cells[0]);
                    if (authorCol > 0 && authorCol < cells.Length && cells[authorCol].Length > 0) entry += $" <color={muted}>({ArabicShaper.Fix(cells[authorCol])})</color>";
                    rows.Add(entry);
                    continue;
                }
                if (l.StartsWith("- "))
                {
                    string b = Clean(l.Substring(2));
                    string lower = b.ToLowerInvariant();
                    if (sketchfab && entryTitle != null)
                    {
                        if (lower.StartsWith("author:")) entryAuthor = Url.Replace(b.Substring(7), "").Trim();
                        else if (lower.StartsWith("source:")) entrySource = b.Substring(7).Trim();
                        else if (lower.StartsWith("licence:") || lower.StartsWith("license:"))
                            entryLicence = Url.Replace(b.Substring(8), "").Split('(')[0].Trim();
                        continue;
                    }
                    if ((lower.StartsWith("source:") || lower.StartsWith("author:")) && !l.Contains("`"))
                        o.Add(new CreditLine(CreditKind.Small, $"<color={muted}>{ArabicShaper.Fix(b)}</color>"));
                    continue;
                }
                // plain paragraph: keep only the "Source: ... / author: ... / licence" sentences of a section intro
                if (sketchfab) continue;
                var keep = l.Split(new[] { ". " }, System.StringSplitOptions.RemoveEmptyEntries)
                            .Select(s => Clean(s))
                            .Where(s => (s.StartsWith("Source:") || s.StartsWith("Author:") || s.StartsWith("Licence") || s.StartsWith("License"))
                                        && !s.Contains("Location"))
                            .ToList();
                if (keep.Count > 0) o.Add(new CreditLine(CreditKind.Small, $"<color={muted}>{string.Join(". ", keep).TrimEnd('.')}.</color>"));
            }
            FlushRows(); FlushEntry();
            o.Add(new CreditLine(CreditKind.Space, ""));
        }
    }
}
