import unicodedata


GOUVERNORATS = {
    'Ariana': (
        'Ariana Ville', 'Ettadhamen', 'Kalaat el Andalous', 'La Soukra',
        'Mnihla', 'Raoued', 'Sidi Thabet',
    ),
    'Béja': (
        'Amdoun', 'Béja Nord', 'Béja Sud', 'Goubellat', 'Medjez el-Bab',
        'Nefza', 'Téboursouk', 'Testour', 'Thibar',
    ),
    'Ben Arous': (
        'Ben Arous', 'Bou Mhel el-Bassatine', 'El Mourouj', 'Ezzahra',
        'Fouchana', 'Hammam Chott', 'Hammam Lif', 'Mégrine', 'Mohamedia',
        'Mornag', 'Nouvelle Médina', 'Radès',
    ),
    'Bizerte': (
        'Bizerte Nord', 'Bizerte Sud', 'El Alia', 'Ghar El Melh', 'Ghezala',
        'Joumine', 'Mateur', 'Menzel Bourguiba', 'Menzel Jemil', 'Ras Jebel',
        'Sejnane', 'Tinja', 'Utique', 'Zarzouna',
    ),
    'Gabès': (
        'El Hamma', 'El Métouia', 'Gabès Médina', 'Gabès Ouest', 'Gabès Sud',
        'Ghannouch', 'Mareth', 'Matmata', 'Menzel El Habib', 'Nouvelle Matmata',
    ),
    'Gafsa': (
        'Belkhir', 'Gafsa Nord', 'Gafsa Sud', 'Guetar', 'Ksar', 'Mdhilla',
        'Métlaoui', 'Moularès', 'Redeyef', 'Sened', 'Sidi Aïch',
    ),
    'Jendouba': (
        'Aïn Draham', 'Balta-Bou Aouane', 'Bou Salem', 'Fernana', 'Ghardimaou',
        'Jendouba Nord', 'Jendouba Sud', 'Oued Mliz', 'Tabarka',
    ),
    'Kairouan': (
        'Bou Hajla', 'Chebika', 'El Alâa', 'Echrarda', 'Haffouz',
        'Hajeb El Ayoun', 'Kairouan Nord', 'Kairouan Sud', 'Nasrallah',
        'Oueslatia', 'Sbikha',
    ),
    'Kasserine': (
        'El Ayoun', 'Ezzouhour', 'Fériana', 'Foussana', 'Hassi Ferid', 'Haïdra',
        'Jedelienne', 'Kasserine Nord', 'Kasserine Sud', 'Majel Bel Abbès',
        'Sbeïtla', 'Sbiba', 'Thala',
    ),
    'Kébili': (
        'Douz Nord', 'Douz Sud', 'Faouar', 'Kébili Nord', 'Kébili Sud',
        'Souk Lahad',
    ),
    'Le Kef': (
        'Dahmani', 'El Ksour', 'Jérissa', 'Kalaat Khasba', 'Kalaat Senan',
        'Le Kef Est', 'Le Kef Ouest', 'Nebeur', 'Sakiet Sidi Youssef', 'Sers',
        'Tajerouine',
    ),
    'Mahdia': (
        'Bou Merdes', 'Chebba', 'Chorbane', 'El Djem', 'Hbira', 'Ksour Essef',
        'Mahdia', 'Melloulèche', 'Ouled Chamekh', 'Sidi Alouane', 'Souassi',
    ),
    'Manouba': (
        'Borj El Amri', 'Douar Hicher', 'El Battan', 'Jedaida', 'Manouba',
        'Mornaguia', 'Oued Ellil', 'Tébourba',
    ),
    'Médenine': (
        'Ben Gardane', 'Beni Khedache', 'Djerba Ajim', 'Djerba Houmt Souk',
        'Djerba Midoun', 'Médenine Nord', 'Médenine Sud', 'Sidi Makhlouf',
        'Zarzis',
    ),
    'Monastir': (
        'Bekalta', 'Bembla', 'Beni Hassen', 'Jemmal', 'Ksar Hellal',
        'Ksibet el-Médiouni', 'Moknine', 'Monastir', 'Ouerdanine', 'Sahline',
        'Sayada-Lamta-Bou Hajar', 'Teboulba', 'Zeramdine',
    ),
    'Nabeul': (
        'Béni Khalled', 'Beni Khiar', 'Bou Argoub', 'Dar Chaâbane El Fehri',
        'El Haouaria', 'Grombalia', 'Hammam Ghezèze', 'Hammamet', 'Kelibia',
        'Korba', 'Menzel Bouzelfa', 'Menzel Temime', 'Nabeul', 'Soliman',
        'Takelsa', 'Tazarka',
    ),
    'Sfax': (
        'Agareb', 'Bir Ali Ben Khalifa', 'El Amra', 'El Hencha', 'Graïba',
        'Jebiniana', 'Kerkennah', 'Mahrès', 'Menzel Chaker', 'Sakiet Eddaïer',
        'Sakiet Ezzit', 'Sfax Médina', 'Sfax Ouest', 'Sfax Sud', 'Skhira',
        'Thyna',
    ),
    'Sidi Bouzid': (
        'Bir El Hafey', 'Cebbala Ouled Asker', 'Jilma', 'Meknassy',
        'Menzel Bouzaiane', 'Mezzouna', 'Ouled Haffouz', 'Regueb',
        'Sidi Ali Ben Aoun', 'Sidi Bouzid Est', 'Sidi Bouzid Ouest',
        'Souk Jedid',
    ),
    'Siliana': (
        'Bargou', 'Bou Arada', 'El Aroussa', 'Gaâfour', 'Kesra', 'Makthar',
        'Rouhia', 'Siliana Nord', 'Siliana Sud', 'Sidi Bou Rouis',
    ),
    'Sousse': (
        'Akouda', 'Bou Ficha', 'Enfidha', 'Hammam Sousse', 'Hergla',
        'Kalâa Kebira', 'Kalâa Seghira', 'Kondar', 'Msaken', 'Sidi Bou Ali',
        'Sidi El Hani', 'Sousse Jawhara', 'Sousse Médina', 'Sousse Riadh',
        'Sousse Sidi Abdelhamid', 'Zaouiet Sousse',
    ),
    'Tataouine': (
        'Bir Lahmar', 'Dhehiba', 'Ghomrassen', 'Remada', 'Smar',
        'Tataouine Nord', 'Tataouine Sud',
    ),
    'Tozeur': ('Degache', 'Hazoua', 'Nefta', 'Tamaghza', 'Tozeur'),
    'Tunis': (
        'Bab Bhar', 'Bab Souika', 'Cité El Khadra', 'Djebel Jelloud',
        'El Hrairia', 'El Kabaria', 'El Menzah', 'El Omrane',
        'El Omrane supérieur', 'El Ouardia', 'Ettahrir', 'La Marsa',
        'Le Bardo', 'Médina', 'Séjoumi', 'Sidi El Béchir', 'Sidi Hassine',
    ),
    'Zaghouan': (
        'Bir Mcherga', 'El Fahs', 'Nadhour', 'Saouaf', 'Zaghouan', 'Zriba',
    ),
}

LIEUX_COURANTS = (
    'Centre-ville',
    'Tunis Centre',
    'Université',
    'Hôtel de ville',
    'Zone industrielle',
    'Quartier Nord',
    'Quartier Sud',
    'Quartier Est',
    'Quartier Ouest',
    'Gare',
    'Port de La Goulette',
    'Gare de Tunis',
    'Gare de Sfax',
    'Gare de Sousse',
    'Gare de Bizerte',
    'Gare de Nabeul',
    'Gare de Monastir',
    'Aéroport Tunis-Carthage',
    'Aéroport Enfidha-Hammamet',
    'Aéroport Habib-Bourguiba de Monastir',
    'Aéroport Sfax-Thyna',
    'Aéroport Djerba-Zarzis',
    'Aéroport Tozeur-Nefta',
    'Aéroport Tabarka-Aïn Draham',
    'Aéroport Gafsa-Ksar',
    'Aéroport Gabès-Matmata',
)

LIEUX_TUNISIE = tuple(dict.fromkeys(
    lieu
    for gouvernorat, delegations in GOUVERNORATS.items()
    for lieu in (gouvernorat, *delegations)
)) + LIEUX_COURANTS


def normaliser_lieu(lieu):
    sans_accents = ''.join(
        caractere
        for caractere in unicodedata.normalize('NFKD', lieu)
        if not unicodedata.combining(caractere)
    )
    return ' '.join(sans_accents.casefold().split())


LIEUX_PAR_CLE = {normaliser_lieu(lieu): lieu for lieu in LIEUX_TUNISIE}
LIEUX_TUNISIE_TRIES = tuple(sorted(LIEUX_TUNISIE, key=normaliser_lieu))
