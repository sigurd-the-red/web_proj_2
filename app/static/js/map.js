/* Interactive map of Creation. The image is shown at its native resolution (5780x3740); marker coordinates are [y from bottom, x] in pixels of that image. */
(() => {
  const mapElement = document.getElementById("map");
  if (!mapElement || typeof L === "undefined") return;

  const map = L.map("map", {
    crs: L.CRS.Simple,
    minZoom: -4,
    maxZoom: 1,
    zoomSnap: 0.25,
    zoomDelta: 0.5,
    zoomControl: true,
    attributionControl: false,
  });

  const imageWidth = 5780;
  const imageHeight = 3740;
  const bounds = [[0, 0], [imageHeight, imageWidth]];
  L.imageOverlay(mapElement.dataset.mapImage, bounds).addTo(map);
  map.fitBounds(bounds);
  map.setMaxBounds(bounds);
  map.setMinZoom(map.getZoom());

  const locations = [
    { name: "The Imperial City", coords: [1900, 3127], description: "The heart of the Realm and seat of the missing Scarlet Empress." },
    { name: "Gem", coords: [598, 2199], description: "The wealthy Southern metropolis. Wealth, splendor, and death await those who dare make the journey there." },
    { name: "The Lap", coords: [1177, 2529], description: "The dullest, most boring city in the world. Nothing ever happens here. So don't you dare visit..." },
    { name: "Paragon", coords: [1182, 2821], description: "Ruled by an undying mortal sorcerer, this colorless city is a place of peace and quiet. As long as one obeys its eternal master." },
    { name: "Chiaroscuro", coords: [1222, 2945], description: "An abandoned city built entirely of glass, filled with relics of a greater age. Few dare travel here." },
    { name: "Nexus", coords: [1927, 3771], description: "A great city with a singular law: everything goes, as long as there is profit to be made." },
    { name: "Lookshy", coords: [1912, 3581], description: "The center of Dragonblooded power in these shattered lands. Endless is their work." },
  ];

  locations.forEach((location) => {
    const popup = document.createElement("div");
    const heading = document.createElement("h5");
    const paragraph = document.createElement("p");
    heading.textContent = location.name;
    paragraph.textContent = location.description;
    popup.append(heading, paragraph);
    L.marker(location.coords).addTo(map).bindPopup(popup);
  });

})();
