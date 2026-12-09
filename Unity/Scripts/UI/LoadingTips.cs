using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>Short, true notes about Cairo, Ramadan and SUTech for the loading screen, plus a few game tips.</summary>
    public static class LoadingTips
    {
        static readonly string[] Cairo =
        {
            "Cairo (al-Qahira) was founded in 969 CE for the Fatimid caliph al-Mu'izz li-Din Allah; El-Moez Street, the old city's spine, carries his name.",
            "Al-Azhar Mosque was founded in 970-972 CE and is one of the oldest universities in the world that is still teaching.",
            "Bab Zuweila (1092) is one of the three gates that survive from the walls of Fatimid Cairo. The two minarets on top belong to the Mosque of al-Mu'ayyad Shaykh.",
            "Taht el-Rab', just outside Bab Zuweila, is known for its workshops that still make Ramadan lanterns by hand from tin and coloured glass.",
            "Khan el-Khalili grew around a caravanserai built in 1382 by the emir Jaharkas al-Khalili, and it is still one of Cairo's busiest markets.",
            "Downtown Cairo (Wust el-Balad) was laid out in the 1860s under Khedive Ismail, with wide boulevards and squares inspired by Paris.",
            "Talaat Harb Square is named after Talaat Harb, the economist who founded Banque Misr in 1920 to build an Egyptian-owned economy.",
            "The 6th of October Bridge runs for about 20 km, carrying traffic high above Downtown Cairo and across the Nile.",
            "Al-Hussein Square, between Al-Azhar and Khan el-Khalili, fills with families, music and food stalls on Ramadan nights until suhoor.",
        };

        static readonly string[] Ramadan =
        {
            "A popular story traces the fanous to Fatimid Cairo, when people carried lanterns to welcome the caliph al-Mu'izz into the city at night.",
            "Another popular story says Cairo's Iftar cannon began by chance in the 15th century, when a new cannon was test-fired exactly at sunset.",
            "The mesaharaty walks the streets before dawn in Ramadan, beating a small drum and calling people by name to wake up for suhoor.",
            "Mawa'id al-Rahman (\"tables of the Merciful\") are free Iftar tables set up in streets all over Egypt, open to anyone at sunset.",
            "Ful medames, slow-cooked fava beans, is the classic Egyptian suhoor. Egyptian ta'ameya is made from fava beans, not chickpeas.",
            "Qatayef and konafa are Egypt's favourite Ramadan sweets; qamar el-din (apricot), karkadeh (hibiscus) and sobia are the Iftar drinks.",
            "Ramadan in Egypt starts when the new crescent moon is sighted; Dar al-Ifta announces it the evening before.",
            "Kids swing their lanterns and sing \"Wahawi ya Wahawi\", one of the best-known Egyptian Ramadan songs.",
            "Ramadan nights in Cairo belong to everyone: Muslim and Christian neighbours, families and visitors share Iftar tables and lantern-lit streets.",
        };

        static readonly string[] Campus =
        {
            "ElSewedy University of Technology (SUTech) is Egypt's first polytechnic university: its B.Tech is about 60% hands-on practice and 40% theory.",
            "Zain studies Cybersecurity and Nour studies Computer Science & AI at SUTech: one keeps smart systems safe, the other builds them.",
            "SUTech's campus stands on the Cairo-Ismailia Desert Road, east of Cairo; in the game it is in the same open world as Downtown.",
        };

        static readonly string[] Game =
        {
            "Tip: sit down at an ahwa (street cafe) to get your energy back. Ful and ta'ameya help too!",
            "Tip: a second player can join at any time as Nour - press A on a free gamepad.",
            "Tip: walk up to people and press E (X on a gamepad) to talk. You can type anything you like to say to them.",
            "Tip: Hero Reputation grows with every good deed. There is no wanted level here - only a city that trusts you more.",
            "Tip: fasting has no penalty in the game, so everyone can play. Ramadan Kareem!",
        };

        public static string Pick(bool campus)
        {
            int r = Random.Range(0, 10);
            string[] set = r < 2 ? Game : campus ? (r < 6 ? Campus : Cairo) : (r < 6 ? Ramadan : Cairo);
            return HeroesOfEgypt.Story.StoryText.Mirror(set[Random.Range(0, set.Length)]);
        }
    }
}
