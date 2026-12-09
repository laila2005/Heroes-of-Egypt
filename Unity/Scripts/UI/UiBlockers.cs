using System;
using System.Collections.Generic;
using System.Reflection;
using HeroesOfEgypt.AI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Is some other full-attention panel open (conversation, story choice, lantern crafting)? Then the pause key is left
    /// to that panel and the HUD hides its hints. Story panels are found by name, so the UI does not break if they change.
    /// </summary>
    public static class UiBlockers
    {
        static readonly string[] StoryPanels = { "HeroesOfEgypt.Story.StoryChoiceUI", "HeroesOfEgypt.Story.LanternCraftUI" };
        static List<PropertyInfo> _props;

        public static bool StoryPanelOpen
        {
            get
            {
                if (_props == null)
                {
                    _props = new List<PropertyInfo>();
                    var asm = typeof(UiBlockers).Assembly;
                    foreach (var name in StoryPanels)
                    {
                        var p = asm.GetType(name)?.GetProperty("IsOpen", BindingFlags.Public | BindingFlags.Static);
                        if (p != null && p.PropertyType == typeof(bool)) _props.Add(p);
                    }
                }
                foreach (var p in _props)
                {
                    try { if ((bool)p.GetValue(null)) return true; }
                    catch (Exception) { /* panel not ready */ }
                }
                return false;
            }
        }

        public static bool AnyOpen => DialogueUI.IsOpen || StoryPanelOpen;
    }
}
