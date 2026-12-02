"""Fictional French suppliers and how their invoices and bank lines read. Written for this project."""

from __future__ import annotations

# kind -> (name parts, descriptions, amount range excl. VAT, recurring monthly, payment methods, VAT rates)
KINDS: dict[str, tuple[list[str], list[str], tuple[float, float], bool, list[str], list[float]]] = {
    "energy": (["Energie", "Volt", "Lumen", "Gaz"], ["Consommation électricité", "Abonnement gaz naturel", "Facture énergie"], (60, 700), True, ["sepa_debit"], [20]),
    "fuel": (["Carbu", "Station", "Relais"], ["Carburant gazole", "Plein SP95"], (35, 130), False, ["card"], [20]),
    "office_supplies": (["Bureau", "Papeterie", "Fourni"], ["Ramettes papier, stylos", "Fournitures de bureau", "Classeurs et enveloppes"], (15, 320), False, ["card", "transfer"], [20]),
    "small_equipment": (["Outil", "Equip", "Brico"], ["Petit outillage", "Rallonges et multiprises", "Matériel d'entretien"], (30, 450), False, ["card", "transfer"], [20]),
    "computer": (["Info", "Micro", "Digit"], ["Ordinateur portable", "Écran 27 pouces", "Clavier et souris", "Imprimante laser"], (60, 2200), False, ["card", "transfer"], [20]),
    "marketplace": (["Marketplace", "Achatnet", "Colisplus"], ["Commande en ligne", "Articles divers", "Commande marketplace"], (12, 380), False, ["card"], [20]),
    "saas": (["Cloud", "Soft", "Logi", "Data"], ["Abonnement logiciel mensuel", "Licence SaaS", "Hébergement et stockage"], (9, 320), True, ["card", "sepa_debit"], [20]),
    "rent": (["Immo", "Foncière", "Bail"], ["Loyer bureaux", "Loyer local commercial"], (700, 4200), True, ["transfer", "sepa_debit"], [20]),
    "vehicle_lease": (["Auto", "Leasing", "Flotte"], ["Location longue durée véhicule"], (280, 950), True, ["sepa_debit"], [20]),
    "maintenance": (["Maint", "Répar", "Service"], ["Contrat de maintenance", "Intervention technicien"], (90, 1600), False, ["transfer"], [20]),
    "insurance": (["Assur", "Mutuelle", "Garantie"], ["Prime multirisque", "Assurance flotte"], (150, 2800), False, ["sepa_debit"], [0]),
    "accountant_lawyer": (["Cabinet", "Conseil", "Avocats"], ["Honoraires juridiques", "Mission de conseil"], (300, 3200), False, ["transfer"], [20]),
    "advertising": (["Pub", "Média", "Affiche"], ["Campagne publicitaire", "Annonce en ligne"], (50, 2100), False, ["card", "transfer"], [20]),
    "train_flight": (["Rail", "Air", "Voyage"], ["Billet aller-retour", "Billet de train"], (35, 620), False, ["card"], [10]),
    "hotel": (["Hôtel", "Résidence", "Auberge"], ["Nuitée", "Hébergement 2 nuits"], (65, 420), False, ["card"], [10]),
    "restaurant": (["Brasserie", "Bistrot", "Table"], ["Déjeuner client", "Repas d'affaires"], (14, 260), False, ["card"], [10]),
    "telecom": (["Télécom", "Fibre", "Mobile"], ["Forfait mobile", "Abonnement fibre"], (25, 160), True, ["sepa_debit"], [20]),
    "bank_fees": (["Banque", "Crédit"], ["Frais de tenue de compte", "Commissions"], (4, 60), True, ["sepa_debit"], [0]),
    "training": (["Formation", "Academy", "Campus"], ["Formation professionnelle", "Séminaire"], (180, 2600), False, ["transfer"], [20]),
    "goods_for_resale": (["Grossiste", "Négoce", "Distri"], ["Marchandises", "Réassort stock"], (180, 8500), False, ["transfer"], [20]),
}
SUFFIX = ["Sud", "Nord", "Plus", "France", "Express", "Pro", "Atlantique", "Alpes", "Centre", "& Fils", "Services", "Direct"]
FORMS = ["SAS", "SARL", "SA", "EURL", ""]
CITIES = ["75011 Paris", "69003 Lyon", "13001 Marseille", "33000 Bordeaux", "31000 Toulouse", "44000 Nantes", "59000 Lille", "67000 Strasbourg"]
STREETS = ["rue de la République", "avenue Jean Jaurès", "boulevard Victor Hugo", "rue Nationale", "place du Marché"]
HEADERS = [("Total HT", "TVA {r} %", "Total TTC"), ("Montant HT", "T.V.A. {r}%", "Net à payer"), ("TOTAL H.T.", "TVA {r} %", "TOTAL TTC"),
           ("Sous-total hors taxes", "TVA ({r} %)", "Montant TTC")]
OTHER_LINES = ["Salaire", "URSSAF", "DGFIP TVA", "Remise chèque", "Virement client", "Retrait DAB"]
