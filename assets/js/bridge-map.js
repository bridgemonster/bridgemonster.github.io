/* Draws the pins listed in #bridge-map-data on #bridge-map. */
(function () {
  var pins = JSON.parse(document.getElementById("bridge-map-data").textContent);
  var map = L.map("bridge-map", { scrollWheelZoom: false }).setView([25, 20], 2);

  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  }).addTo(map);

  pins.forEach(function (pin) {
    var popup = document.createElement("div");
    var link = document.createElement("a");
    link.href = pin.url;
    if (pin.photo) {
      var photo = document.createElement("img");
      photo.src = pin.photo;
      photo.alt = "";
      link.appendChild(photo);
    }
    link.appendChild(document.createTextNode(pin.name));
    popup.className = "bridge-popup";
    popup.appendChild(link);
    var place = document.createElement("span");
    place.textContent = (pin.place || "") + (pin.approximate ? " (approximate location)" : "");
    popup.appendChild(place);
    L.marker([pin.lat, pin.lng], { title: pin.name, alt: pin.name }).addTo(map).bindPopup(popup);
  });

  if (pins.length) {
    map.fitBounds(pins.map(function (pin) { return [pin.lat, pin.lng]; }), { padding: [40, 40], maxZoom: 14 });
  }
})();
