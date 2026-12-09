using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>The settings rows (volume, music, look sensitivity, quality, guidance, fullscreen), shared by the main menu and the pause menu.</summary>
    public static class SettingsPanel
    {
        /// <summary>Builds the rows into `parent` (stretched); returns the first control to select.</summary>
        public static Selectable Build(RectTransform parent, UiPalette pal, Action onBack)
        {
            var col = UiFactory.Rect("SettingsRows", parent).Stretch();
            UiFactory.VLayout(col.gameObject, 0, 0, 0, 0, 12f);
            var items = new List<Selectable>();

            Text volumeValue = null;
            var vol = UiFactory.Slider(Row(col, pal, "Master volume", "Music, voices and effects", out var vSlot, out volumeValue), pal, 0f, 1f, GameSettings.MasterVolume,
                                       v => { GameSettings.MasterVolume = v; volumeValue.text = Mathf.RoundToInt(v * 100f) + "%"; });
            Fit(vol, vSlot, pal);
            volumeValue.text = Mathf.RoundToInt(GameSettings.MasterVolume * 100f) + "%";
            items.Add(vol);

            Text musicValue = null;
            var mus = UiFactory.Slider(Row(col, pal, "Music volume", "Background music (the city keeps its sounds)", out var mSlot, out musicValue), pal, 0f, 1f, GameSettings.MusicVolume,
                                       v => { GameSettings.MusicVolume = v; musicValue.text = Mathf.RoundToInt(v * 100f) + "%"; });
            Fit(mus, mSlot, pal);
            musicValue.text = Mathf.RoundToInt(GameSettings.MusicVolume * 100f) + "%";
            items.Add(mus);

            Text lookValue = null;
            var look = UiFactory.Slider(Row(col, pal, "Look sensitivity", "Mouse and right stick, both players", out var lSlot, out lookValue), pal, 0.25f, 3f, GameSettings.LookSensitivity,
                                        v => { GameSettings.LookSensitivity = v; lookValue.text = v.ToString("0.00") + "×"; });
            Fit(look, lSlot, pal);
            lookValue.text = GameSettings.LookSensitivity.ToString("0.00") + "×";
            items.Add(look);

            var names = QualitySettings.names;
            if (names != null && names.Length > 0)
            {
                var q = UiFactory.Stepper(Row(col, pal, "Graphics quality", "Lower it if the game feels slow", out var qSlot, out var qValue), pal, names, GameSettings.Quality,
                                          i => GameSettings.Quality = i);
                Fit(q, qSlot, pal);
                qValue.text = "";
                items.Add(q);
            }

            var gNames = new[] { "Full: route arrows + marker", "Marker only", "Off" };
            var guide = UiFactory.Stepper(Row(col, pal, "Guidance", "Gold arrows on the street, the goal marker, tips", out var gSlot, out var gValue), pal, gNames, (int)GameSettings.Guidance,
                                          i => GameSettings.Guidance = (GameSettings.GuidanceMode)i);
            Fit(guide, gSlot, pal);
            gValue.text = "";
            items.Add(guide);

            var sr = UiFactory.Switch(Row(col, pal, "Ambulance siren", "Its sound; the lights keep flashing. While driving: N / D-pad down", out var sSlot, out var sValue),
                                      pal, GameSettings.SirenSound, v => GameSettings.SirenSound = v);
            var srt = (RectTransform)sr.transform;
            srt.SetParent(sSlot, false);
            srt.At(new Vector2(0f, 0.5f), Vector2.zero, new Vector2(70f, 34f), new Vector2(0f, 0.5f));
            sValue.text = "";
            AddRowHighlight(sr, pal);
            items.Add(sr);

            var fs = UiFactory.Switch(Row(col, pal, "Fullscreen", Application.isEditor ? "Applies in the built game" : "Borderless fullscreen window", out var fSlot, out var fValue),
                                      pal, GameSettings.Fullscreen, v => GameSettings.Fullscreen = v);
            var frt = (RectTransform)fs.transform;
            frt.SetParent(fSlot, false);
            frt.At(new Vector2(0f, 0.5f), Vector2.zero, new Vector2(70f, 34f), new Vector2(0f, 0.5f));
            fValue.text = "";
            AddRowHighlight(fs, pal);
            items.Add(fs);

            UiFactory.Rect("Spacer", col).Layout(-1f, 8f);
            var back = UiFactory.Button(col, "Back", pal, () => { UiAudio.Play(UiAudio.Back); onBack?.Invoke(); });
            back.Layout(-1f, 58f);
            items.Add(back);

            UiFactory.LinkVertical(items);
            return items[0];
        }

        /// <summary>One row: name + hint on the left, a slot for the control, a value read-out on the right.</summary>
        static RectTransform Row(RectTransform col, UiPalette pal, string name, string hint, out RectTransform slot, out Text value)
        {
            var row = UiFactory.Rect("Row_" + name, col);
            row.Layout(-1f, 78f);
            var bg = UiFactory.Img(row, "Bg", UiSprites.Rounded(14), pal.PanelSoft.A(0.55f));
            bg.rectTransform.Stretch();
            var ring = UiFactory.Img(row, "Ring", UiSprites.RoundedRing(14, 2f), Color.clear);
            ring.rectTransform.Stretch();
            var n = UiFactory.Label(row, "Name", name, 23, pal.Text, TextAnchor.LowerLeft, null, FontStyle.Bold);
            n.rectTransform.anchorMin = new Vector2(0f, 0.5f); n.rectTransform.anchorMax = new Vector2(0.45f, 1f);
            n.rectTransform.offsetMin = new Vector2(24f, 0f); n.rectTransform.offsetMax = new Vector2(0f, -8f);
            var h = UiFactory.Label(row, "Hint", hint, 15, pal.TextMuted, TextAnchor.UpperLeft);
            h.rectTransform.anchorMin = new Vector2(0f, 0f); h.rectTransform.anchorMax = new Vector2(0.45f, 0.5f);
            h.rectTransform.offsetMin = new Vector2(24f, 6f); h.rectTransform.offsetMax = new Vector2(0f, -2f);
            slot = UiFactory.Rect("Slot", row);
            slot.anchorMin = new Vector2(0.46f, 0f); slot.anchorMax = new Vector2(0.86f, 1f);
            slot.offsetMin = Vector2.zero; slot.offsetMax = Vector2.zero;
            value = UiFactory.Label(row, "Value", "", 21, pal.Accent, TextAnchor.MiddleRight, null, FontStyle.Bold);
            value.rectTransform.anchorMin = new Vector2(0.86f, 0f); value.rectTransform.anchorMax = new Vector2(1f, 1f);
            value.rectTransform.offsetMin = Vector2.zero; value.rectTransform.offsetMax = new Vector2(-22f, 0f);
            return slot;
        }

        static void Fit(Selectable s, RectTransform slot, UiPalette pal)
        {
            var rt = (RectTransform)s.transform;
            rt.SetParent(slot, false);
            rt.anchorMin = new Vector2(0f, 0.5f); rt.anchorMax = new Vector2(1f, 0.5f);
            rt.pivot = new Vector2(0.5f, 0.5f);
            rt.sizeDelta = new Vector2(0f, s is UiStepper ? 46f : 34f);
            rt.anchoredPosition = Vector2.zero;
            AddRowHighlight(s, pal);
        }

        /// <summary>The whole row lights up when its control is selected.</summary>
        static void AddRowHighlight(Selectable s, UiPalette pal)
        {
            pal ??= UiTheme.Current;
            var row = s.transform.parent ? s.transform.parent.parent : null;     // control -> slot -> row
            if (!row) return;
            var fx = s.gameObject.GetComponent<FancyButton>();
            if (!fx) fx = s.gameObject.AddComponent<FancyButton>();
            fx.target = s;
            fx.fill = row.Find("Bg")?.GetComponent<Image>();
            fx.ring = row.Find("Ring")?.GetComponent<Image>();
            fx.label = row.Find("Name")?.GetComponent<Text>();
            fx.fillNormal = pal.PanelSoft.A(0.55f); fx.fillSelected = pal.PanelSoft.A(0.95f);
            fx.ringNormal = pal.Accent.A(0f); fx.ringSelected = pal.Accent;
            fx.labelNormal = pal.Text; fx.labelSelected = pal.Accent;
        }
    }
}
