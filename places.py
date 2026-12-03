"""Public meetup locations. Street-address pins come from NYC Planning GeoSearch.

Venue and neighborhood websites document the food choices. At parks and larger
buildings the pinned entrance or street corner is an OpenStreetMap node (© OSM
contributors, https://www.openstreetmap.org/copyright).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Place:
    area: str
    borough: str
    landmark: str
    approach: str
    point: tuple[float, float]
    nearby: str
    source: str

    @property
    def name(self) -> str:
        return f"{self.landmark} · {self.approach}"


PLACES = (
    Place("Union Square", "Manhattan", "Union Square Park", "northeast park entrance at E 17th St",
          (40.736556, -73.989158),  # OSM node 10174832770
          "Union Square Cafe or Daily Provisions",
          "https://www.unionsquarecafe.com/location/union-square-cafe/"),
    Place("Lower East Side", "Manhattan", "Essex Market", "northeast corner of Essex St and Broome St",
          (40.717682, -73.988553),  # OSM node 13033140332
          "Davidovich Bakery or Shopsin’s at Essex Market",
          "https://www.essexmarket.nyc/vendors"),
    Place("Madison Square Park", "Manhattan", "Roscoe Conkling monument", "park path near E 23rd St and Madison Ave",
          (40.741268, -73.988105), "Shake Shack in the park or Eataly Flatiron",
          "https://madisonsquarepark.org/park/park-guide/location/roscoe-conkling-monument/"),
    Place("Grand Central", "Manhattan", "Grand Central Terminal", "sidewalk at the central E 42nd St doors",
          (40.752248, -73.977582), "Veselka or Grand Central Oyster Bar",
          "https://grandcentralterminal.com/shop-and-dine/"),
    Place("Chelsea", "Manhattan", "Chelsea Market", "southwest corner of Ninth Ave and W 16th St",
          (40.742283, -74.004568),  # OSM node 8262308742
          "Los Tacos No. 1 or Los Mariscos",
          "https://www.chelseamarket.com/directory-food-and-beverage"),
    Place("Central Harlem", "Manhattan", "Sylvia’s", "sidewalk at 328 Malcolm X Blvd",
          (40.808596, -73.944429), "Sylvia’s or Red Rooster Harlem",
          "https://sylviasrestaurant.com/"),
    Place("Washington Heights", "Manhattan", "Malecón", "sidewalk at 4141 Broadway",
          (40.846512, -73.938894), "Malecón for Dominican rotisserie chicken",
          "https://maleconnyc.com/page/locations"),

    Place("Downtown Brooklyn", "Brooklyn", "City Point", "Albee Square West entrance at 445 Albee Sq W",
          (40.690673, -73.983302),  # Albee Square West door, OSM node 10651869819
          "Brooklyn Dumpling Shop or DeKalb Pizza at DeKalb Market Hall",
          "https://www.dekalbmarkethall.com/vendors/"),
    Place("DUMBO", "Brooklyn", "Juliana’s Pizza", "sidewalk at 19 Old Fulton St",
          (40.702751, -73.993435), "Juliana’s or Grimaldi’s for pizza",
          "https://www.julianaspizza.com/contact/"),
    Place("Williamsburg", "Brooklyn", "Devoción", "sidewalk at 148 Grand St",
          (40.714570, -73.962100), "Colombian coffee and pastries at Devoción",
          "https://www.devocion.com/pages/cafes"),
    Place("East Williamsburg", "Brooklyn", "Moore Street Market", "sidewalk at 110 Moore St",
          (40.703551, -73.941138), "Ramonita Restaurant or the American Coffee Shop at Moore Street Market",
          "https://publicmarkets.nyc/moore-street-market"),
    Place("Sunset Park", "Brooklyn", "Japan Village", "west corner of Third Ave and 35th St",
          (40.656182, -74.006132),  # OSM node 11083730255
          "Umami House or Cafe Japon in Japan Village",
          "https://www.japanvillage.com/"),
    Place("Brownsville", "Brooklyn", "Brownsville Community Culinary Center", "sidewalk at 69 Belmont Ave",
          (40.669025, -73.907891), "Belmont Café at the culinary center",
          "https://www.thebccc.org/belmont-cafe"),
    Place("Coney Island", "Brooklyn", "Nathan’s Famous", "sidewalk at 1310 Surf Ave",
          (40.575285, -73.981469), "Nathan’s Famous or Williams Candy",
          "https://franchise.nathansfamous.com/our-history/"),

    Place("Astoria", "Queens", "Bohemian Hall & Beer Garden", "sidewalk at 29-19 24th Ave",
          (40.772740, -73.915718), "Czech food at Bohemian Hall",
          "https://www.bohemianhall.com/"),
    Place("Jackson Heights", "Queens", "Jackson Diner", "sidewalk at 37-47 74th St",
          (40.747509, -73.891279), "Jackson Diner for Indian food or Nepali Bhanchha Ghar for momos",
          "https://www.jacksondiner.com/"),
    Place("Flushing", "Queens", "New World Mall", "southeast corner of Roosevelt Ave and Main St",
          (40.759526, -73.829987),  # OSM node 8075439992
          "Joe’s Steam Rice Roll or Tarim Uyghur Food in the food court",
          "https://www.newworldmallnyc.com/food-court"),
    Place("Forest Hills", "Queens", "Eddie’s Sweet Shop", "sidewalk at 105-29 Metropolitan Ave",
          (40.710138, -73.847303), "Ice cream and sundaes at Eddie’s Sweet Shop",
          "https://www.nysenate.gov/newsroom/press-releases/2026/joseph-p-addabbo-jr/senator-addabbo-recognizes-eddies-sweet-shop"),
    Place("Jamaica", "Queens", "Jamaica Farmers Market site", "sidewalk at 90-38 160th St",
          (40.704140, -73.799747), "Pancafé or Chorizos Llaneros in nearby Jamaica Market",
          "https://gjdc.org/community-engagement/jamaica-market/"),
    Place("Floral Park", "Queens", "JD Indian Cuisine", "sidewalk at 256-01 Hillside Ave",
          (40.736899, -73.711452), "JD Indian Cuisine for North Indian dishes",
          "https://www.jacksondiner.com/"),
    Place("Rockaway Park", "Queens", "The Rockaway Hotel", "sidewalk at 108-10 Rockaway Beach Dr",
          (40.581546, -73.830139), "Rockaway Beach Bakery or Margie’s",
          "https://www.therockawayhotel.com/rockaway-beach-restaurants"),

    Place("Port Morris", "Bronx", "Hudson Smokehouse", "sidewalk at 37 Bruckner Blvd",
          (40.807112, -73.927653), "Hudson Smokehouse for barbecue",
          "https://hudsonbbq.com/"),
    Place("Concourse", "Bronx", "Court Deli", "sidewalk at 96 E 161st St",
          (40.826980, -73.924588), "Court Deli or Yankee Tavern",
          "https://www.161bid.org/directory-map"),
    Place("Belmont", "Bronx", "Arthur Avenue Retail Market", "southeast corner of Arthur Ave and E 186th St",
          (40.854698, -73.888189),  # OSM node 11504456321
          "Mike’s Deli or Funici A’Pizza in the market",
          "https://edc.nyc/arthur-avenue-market"),
    Place("Van Cortlandt Park", "Bronx", "Lloyd’s Carrot Cake", "sidewalk at 6087 Broadway",
          (40.894029, -73.896710), "Carrot cake at Lloyd’s across from the park",
          "https://www.lloydscarrotcake.com/visit"),
    Place("City Island", "Bronx", "Original Crab Shanty", "sidewalk at 361 City Island Ave",
          (40.848616, -73.787371), "Original Crab Shanty for seafood",
          "https://www.originalcrabshanty.com/contacts/"),

    Place("St. George", "Staten Island", "St. George Theatre", "sidewalk at 35 Hyatt St",
          (40.642059, -74.077327), "Enoteca Maria or Pier 76",
          "https://stgeorgetheatre.com/restaurants-and-hotels/"),
    Place("Port Richmond", "Staten Island", "Denino’s Pizzeria", "sidewalk at 524 Port Richmond Ave",
          (40.630176, -74.140353), "Thin-crust pizza at Denino’s",
          "https://www.deninos.com/"),
    Place("New Dorp", "Staten Island", "Piece-A-Cake", "sidewalk at 177 New Dorp Ln",
          (40.573455, -74.114806), "Piece-A-Cake bakery or La Strada for Italian food",
          "https://newdorplanedistrict.com/business_category/food-drink/"),
    Place("Tottenville", "Staten Island", "Main Street Coffee", "sidewalk at 173 Main St",
          (40.510810, -74.248350), "Espresso, coffee, and breakfast at Main Street Coffee",
          "https://mainstreetcoffeeny.com/locations/"),
)
