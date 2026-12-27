TRADUZIONI_NAZIONI = {
    "Italia": ("Italy", "Italie", "en", "Italien", "Italia"),
    "Italia e Europa": ("Italy & Europe", "Italie et Europe", "en", "Italien & Europa", "Italia y Europa"),
    "Paesi Bassi e Europa": ("Netherlands & Europe", "Pays-Bas et Europe", "aux", "Niederlande & Europa", "Países Bajos y Europa"),
    "Spagna": ("Spain", "Espagne", "en", "Spanien", "España"),
    "Germania": ("Germany", "Allemagne", "en", "Deutschland", "Alemania"),
    "Stati Uniti e Mondo": ("United States & World", "États-Unis et Monde", "aux", "USA & Welt", "Estados Unidos y Mundo"),
    "Francia": ("France", "France", "en", "Frankreich", "Francia"),
    "Portogallo": ("Portugal", "Portugal", "au", "Portugal", "Portugal"),
    "Svizzera e Mondo": ("Switzerland & World", "Suisse et Monde", "en", "Schweiz & Welt", "Suiza y Mundo"),
    "Regno Unito": ("United Kingdom", "Royaume-Uni", "au", "Vereinigtes Königreich", "Reino Unido"),
    "Austria": ("Austria", "Autriche", "en", "Österreich", "Austria"),
    "Belgio": ("Belgium", "Belgique", "en", "Belgien", "Bélgica"),
    "Polonia": ("Poland", "Pologne", "en", "Polen", "Polonia"),
    "Grecia": ("Greece", "Grèce", "en", "Griechenland", "Grecia"),
    "Emirati Arabi Uniti": ("United Arab Emirates", "Émirats Arabes Unis", "aux", "Vereinigte Arabische Emirate", "Emiratos Árabes Unidos"),
    "Canada": ("Canada", "Canada", "au", "Kanada", "Canadá"),
    "Australia": ("Australia", "Australie", "en", "Australien", "Australia"),
    "Brasile": ("Brazil", "Brésil", "au", "Brasilien", "Brasil"),
    "48 Nazioni nel Mondo": ("48 Countries Worldwide", "48 Pays dans le Monde", "dans", "48 Länder weltweit", "48 Países en el Mundo"),
}


def formatta_traduzioni_portale(nazione_it: str, url: str) -> dict:
    """Restituisce la scritta 'Questo immobile è pubblicato...' in IT, EN, FR, DE, ES."""
    en, fr, prep_fr, de, es = TRADUZIONI_NAZIONI.get(
        nazione_it, ("Worldwide", "Monde", "dans le", "weltweit", "el Mundo")
    )
    return {
        "it": f"Questo immobile è pubblicato in {nazione_it}: {url}",
        "en": f"This property is published in {en}: {url}",
        "fr": f"Ce bien est publié {prep_fr} {fr} : {url}",
        "de": f"Diese Immobilie ist veröffentlicht in {de}: {url}",
        "es": f"Este inmueble está publicado en {es}: {url}",
    }
