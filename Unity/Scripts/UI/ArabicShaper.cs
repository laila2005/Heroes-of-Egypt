using System;
using System.Collections.Generic;
using System.Text;
using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Small Arabic text support for Unity's UI Text, which neither joins Arabic letters nor lays text out right to left.
    ///  1. Shape: letters -> Unicode presentation forms (isolated / initial / medial / final, lam-alef ligatures).
    ///  2. Visual order: a light bidi pass that reverses the Arabic runs so a left-to-right renderer shows them correctly;
    ///     Latin words and numbers inside Arabic text keep their own direction, brackets are mirrored.
    ///  3. Wrap: optional word wrap done in logical order before reordering, so multi-line Arabic reads top to bottom.
    /// Enough for titles, names, ranks and NPC lines; not a full Unicode bidi implementation. Harakat are dropped.
    /// Needs a font with Arabic presentation forms (Arial, Segoe UI, Tahoma, Sakkal Majalla on Windows: see UiTheme).
    /// </summary>
    public static class ArabicShaper
    {
        // [isolated, final, initial, medial]; '\0' = that form does not exist (the letter does not join on that side)
        static readonly Dictionary<char, char[]> Forms = new Dictionary<char, char[]>
        {
            ['ء'] = F(0xFE80, 0, 0, 0),             // hamza
            ['آ'] = F(0xFE81, 0xFE82, 0, 0),        // alef madda
            ['أ'] = F(0xFE83, 0xFE84, 0, 0),        // alef hamza above
            ['ؤ'] = F(0xFE85, 0xFE86, 0, 0),        // waw hamza
            ['إ'] = F(0xFE87, 0xFE88, 0, 0),        // alef hamza below
            ['ئ'] = F(0xFE89, 0xFE8A, 0xFE8B, 0xFE8C),
            ['ا'] = F(0xFE8D, 0xFE8E, 0, 0),        // alef
            ['ب'] = F(0xFE8F, 0xFE90, 0xFE91, 0xFE92),
            ['ة'] = F(0xFE93, 0xFE94, 0, 0),        // teh marbuta
            ['ت'] = F(0xFE95, 0xFE96, 0xFE97, 0xFE98),
            ['ث'] = F(0xFE99, 0xFE9A, 0xFE9B, 0xFE9C),
            ['ج'] = F(0xFE9D, 0xFE9E, 0xFE9F, 0xFEA0),
            ['ح'] = F(0xFEA1, 0xFEA2, 0xFEA3, 0xFEA4),
            ['خ'] = F(0xFEA5, 0xFEA6, 0xFEA7, 0xFEA8),
            ['د'] = F(0xFEA9, 0xFEAA, 0, 0),        // dal
            ['ذ'] = F(0xFEAB, 0xFEAC, 0, 0),        // thal
            ['ر'] = F(0xFEAD, 0xFEAE, 0, 0),        // reh
            ['ز'] = F(0xFEAF, 0xFEB0, 0, 0),        // zain
            ['س'] = F(0xFEB1, 0xFEB2, 0xFEB3, 0xFEB4),
            ['ش'] = F(0xFEB5, 0xFEB6, 0xFEB7, 0xFEB8),
            ['ص'] = F(0xFEB9, 0xFEBA, 0xFEBB, 0xFEBC),
            ['ض'] = F(0xFEBD, 0xFEBE, 0xFEBF, 0xFEC0),
            ['ط'] = F(0xFEC1, 0xFEC2, 0xFEC3, 0xFEC4),
            ['ظ'] = F(0xFEC5, 0xFEC6, 0xFEC7, 0xFEC8),
            ['ع'] = F(0xFEC9, 0xFECA, 0xFECB, 0xFECC),
            ['غ'] = F(0xFECD, 0xFECE, 0xFECF, 0xFED0),
            ['ـ'] = F(0x0640, 0x0640, 0x0640, 0x0640), // tatweel
            ['ف'] = F(0xFED1, 0xFED2, 0xFED3, 0xFED4),
            ['ق'] = F(0xFED5, 0xFED6, 0xFED7, 0xFED8),
            ['ك'] = F(0xFED9, 0xFEDA, 0xFEDB, 0xFEDC),
            ['ل'] = F(0xFEDD, 0xFEDE, 0xFEDF, 0xFEE0),
            ['م'] = F(0xFEE1, 0xFEE2, 0xFEE3, 0xFEE4),
            ['ن'] = F(0xFEE5, 0xFEE6, 0xFEE7, 0xFEE8),
            ['ه'] = F(0xFEE9, 0xFEEA, 0xFEEB, 0xFEEC),
            ['و'] = F(0xFEED, 0xFEEE, 0, 0),        // waw
            ['ى'] = F(0xFEEF, 0xFEF0, 0, 0),        // alef maksura
            ['ي'] = F(0xFEF1, 0xFEF2, 0xFEF3, 0xFEF4),
            // letters Egyptians use for foreign words (Presentation Forms-A)
            ['پ'] = F(0xFB56, 0xFB57, 0xFB58, 0xFB59), // peh
            ['چ'] = F(0xFB7A, 0xFB7B, 0xFB7C, 0xFB7D), // tcheh
            ['ڤ'] = F(0xFB6A, 0xFB6B, 0xFB6C, 0xFB6D), // veh
            ['گ'] = F(0xFB92, 0xFB93, 0xFB94, 0xFB95), // gaf
            ['ی'] = F(0xFBFC, 0xFBFD, 0xFBFE, 0xFBFF), // farsi yeh
        };

        static char[] F(int iso, int fin, int ini, int med) => new[] { (char)iso, (char)fin, (char)ini, (char)med };

        enum Dir : byte { L, R, N }

        public static bool IsArabic(char c) =>
            (c >= '؀' && c <= 'ۿ') || (c >= 'ݐ' && c <= 'ݿ') ||
            (c >= 'ﭐ' && c <= '﷿') || (c >= 'ﹰ' && c <= '﻿');

        public static bool HasArabic(string s)
        {
            if (string.IsNullOrEmpty(s)) return false;
            foreach (char c in s) if (IsArabic(c)) return true;
            return false;
        }

        static bool IsHaraka(char c) => (c >= 'ً' && c <= 'ٟ') || c == 'ٰ' || (c >= 'ۖ' && c <= 'ۭ');
        static bool IsArabicDigit(char c) => (c >= '٠' && c <= '٩') || (c >= '۰' && c <= '۹');
        static bool JoinsNext(char c) => Forms.TryGetValue(c, out var f) && f[2] != '\0';
        static bool JoinsPrev(char c) => Forms.TryGetValue(c, out var f) && f[1] != '\0';

        static bool LamAlef(char next, out char iso, out char fin)
        {
            switch (next)
            {
                case 'آ': iso = 'ﻵ'; fin = 'ﻶ'; return true;
                case 'أ': iso = 'ﻷ'; fin = 'ﻸ'; return true;
                case 'إ': iso = 'ﻹ'; fin = 'ﻺ'; return true;
                case 'ا': iso = 'ﻻ'; fin = 'ﻼ'; return true;
                default: iso = fin = '\0'; return false;
            }
        }

        /// <summary>Letters -> joined presentation forms. Still in logical (reading) order.</summary>
        public static string Shape(string s)
        {
            if (!HasArabic(s)) return s;
            var chars = new List<char>(s.Length);
            foreach (char c in s) if (!IsHaraka(c)) chars.Add(c);
            var sb = new StringBuilder(chars.Count);
            for (int i = 0; i < chars.Count; i++)
            {
                char c = chars[i];
                if (!Forms.TryGetValue(c, out var f)) { sb.Append(c); continue; }
                char prev = i > 0 ? chars[i - 1] : '\0';
                char next = i + 1 < chars.Count ? chars[i + 1] : '\0';
                bool joinPrev = JoinsNext(prev) && JoinsPrev(c);
                if (c == 'ل' && LamAlef(next, out char iso, out char fin))
                {
                    sb.Append(joinPrev ? fin : iso);
                    i++;                                     // the alef is part of the ligature
                    continue;
                }
                bool joinNext = JoinsNext(c) && JoinsPrev(next);
                char o = joinPrev && joinNext ? f[3] : joinPrev ? f[1] : joinNext ? f[2] : f[0];
                sb.Append(o == '\0' ? f[0] : o);
            }
            return sb.ToString();
        }

        static Dir Classify(char c)
        {
            if (IsArabic(c) && !IsArabicDigit(c)) return Dir.R;
            if (char.IsLetterOrDigit(c)) return Dir.L;
            return Dir.N;
        }

        /// <summary>True when the first strong character is Arabic (the line reads right to left).</summary>
        public static bool IsRtl(string s)
        {
            if (string.IsNullOrEmpty(s)) return false;
            foreach (char c in s)
            {
                var d = Classify(c);
                if (d == Dir.R) return true;
                if (d == Dir.L) return false;
            }
            return false;
        }

        static char Mirror(char c)
        {
            switch (c)
            {
                case '(': return ')'; case ')': return '(';
                case '[': return ']'; case ']': return '[';
                case '{': return '}'; case '}': return '{';
                case '<': return '>'; case '>': return '<';
                case '«': return '»'; case '»': return '«';
                default: return c;
            }
        }

        /// <summary>One line of (already shaped) logical text -> visual left-to-right order.</summary>
        public static string ToVisual(string line, bool? rtlParagraph = null)
        {
            if (string.IsNullOrEmpty(line) || !HasArabic(line)) return line;
            int n = line.Length;
            var dirs = new Dir[n];
            for (int i = 0; i < n; i++) dirs[i] = Classify(line[i]);
            bool rtl = rtlParagraph ?? IsRtl(line);
            Dir para = rtl ? Dir.R : Dir.L;

            // neutrals between two runs of the same direction take it; otherwise the paragraph direction
            for (int i = 0; i < n;)
            {
                if (dirs[i] != Dir.N) { i++; continue; }
                int j = i;
                while (j < n && dirs[j] == Dir.N) j++;
                Dir before = i > 0 ? dirs[i - 1] : para, after = j < n ? dirs[j] : para;
                Dir d = before == after ? before : para;
                for (int k = i; k < j; k++) dirs[k] = d;
                i = j;
            }

            var levels = new int[n];
            var chars = line.ToCharArray();
            int max = 0;
            for (int i = 0; i < n; i++)
            {
                levels[i] = rtl ? (dirs[i] == Dir.R ? 1 : 2) : (dirs[i] == Dir.R ? 1 : 0);
                if ((levels[i] & 1) == 1) chars[i] = Mirror(chars[i]);
                max = Mathf.Max(max, levels[i]);
            }
            for (int lvl = max; lvl >= 1; lvl--)
            {
                for (int i = 0; i < n;)
                {
                    if (levels[i] < lvl) { i++; continue; }
                    int j = i;
                    while (j < n && levels[j] >= lvl) j++;
                    Array.Reverse(chars, i, j - i);
                    Array.Reverse(levels, i, j - i);
                    i = j;
                }
            }
            return new string(chars);
        }

        /// <summary>Shape + visual order, line by line. Returns the input unchanged when it has no Arabic.</summary>
        public static string Fix(string s)
        {
            if (!HasArabic(s)) return s;
            var shaped = Shape(s);
            if (shaped.IndexOf('\n') < 0) return ToVisual(shaped);
            var lines = shaped.Split('\n');
            for (int i = 0; i < lines.Length; i++) lines[i] = ToVisual(lines[i]);
            return string.Join("\n", lines);
        }

        /// <summary>Like Fix, but always lays the line out right to left (e.g. "1 رمضان" where the line starts with a number).</summary>
        public static string FixRtl(string s) => HasArabic(s) ? ToVisual(Shape(s), true) : s;

        /// <summary>
        /// Shape, word-wrap to maxWidth (UI units at the given font size) in reading order, then put every line in visual
        /// order. Use with Text.horizontalOverflow = Overflow so Unity doesn't wrap the reversed text again.
        /// </summary>
        public static string FixWrapped(string s, Font font, int size, FontStyle style, float maxWidth, out bool rtl)
        {
            rtl = false;
            if (!HasArabic(s)) return s;
            var shaped = Shape(s);
            rtl = IsRtl(shaped);
            if (font == null || maxWidth <= 1f) return Fix(s);
            font.RequestCharactersInTexture(shaped + " ", size, style);
            float Advance(char c) => font.GetCharacterInfo(c, out var ci, size, style) ? ci.advance : size * 0.5f;
            float Measure(string w) { float t = 0f; foreach (char c in w) t += Advance(c); return t; }
            float space = Advance(' '), limit = maxWidth * 0.97f;

            var sb = new StringBuilder();
            var line = new StringBuilder();
            foreach (var para in shaped.Split('\n'))
            {
                line.Clear();
                float lineW = 0f;
                foreach (var w in para.Split(' '))
                {
                    float ww = Measure(w);
                    if (line.Length > 0 && lineW + space + ww > limit)
                    {
                        if (sb.Length > 0) sb.Append('\n');
                        sb.Append(ToVisual(line.ToString(), rtl));
                        line.Clear(); lineW = 0f;
                    }
                    if (line.Length > 0) { line.Append(' '); lineW += space; }
                    line.Append(w); lineW += ww;
                }
                if (sb.Length > 0) sb.Append('\n');
                sb.Append(ToVisual(line.ToString(), rtl));
            }
            return sb.ToString();
        }
    }
}
