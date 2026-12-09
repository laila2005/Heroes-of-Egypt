using System.Collections.Generic;
using System.Linq;

namespace HeroesOfEgypt.Missions
{
    /// <summary>Keeps track of all missions in the loaded scenes and which ones are active.</summary>
    public static class MissionManager
    {
        static readonly List<Mission> All = new List<Mission>();

        public static IReadOnlyList<Mission> Missions => All;
        public static IEnumerable<Mission> Active => All.Where(m => m && m.State == MissionState.Active);

        public static void Register(Mission m)
        {
            All.RemoveAll(x => x == null);
            if (!All.Contains(m)) All.Add(m);
        }

        public static Mission Find(string id) => All.FirstOrDefault(m => m && m.missionId == id);

        public static bool Start(string id)
        {
            var m = Find(id);
            if (m == null) return false;
            m.Begin();
            return true;
        }
    }
}
