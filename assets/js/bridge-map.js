/* Draws the pins listed in #bridge-map-data on #bridge-map. */
(function () {
  var pins = JSON.parse(document.getElementById("bridge-map-data").textContent);
  var map = L.map("bridge-map", { scrollWheelZoom: false }).setView([25, 20], 2);

  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  }).addTo(map);

  // Posts about the same place share one pin, which lists them all.
  var places = {};
  pins.forEach(function (pin) {
    var key = pin.lat + "," + pin.lng;
    (places[key] = places[key] || []).push(pin);
  });

  Object.keys(places).forEach(function (key) {
    var posts = places[key];
    var popup = document.createElement("div");
    popup.className = "bridge-popup";
    posts.forEach(function (pin, index) {
      var link = document.createElement("a");
      link.href = pin.url;
      if (pin.photo && index === 0) {
        var photo = document.createElement("img");
        photo.src = pin.photo;
        photo.alt = "";
        link.appendChild(photo);
      }
      link.appendChild(document.createTextNode(pin.name));
      popup.appendChild(link);
    });
    var place = document.createElement("span");
    place.textContent = (posts[0].place || "") + (posts[0].approximate ? " (approximate location)" : "");
    popup.appendChild(place);
    var title = posts.map(function (pin) { return pin.name; }).join(", ");
    L.marker([posts[0].lat, posts[0].lng], { title: title, alt: title }).addTo(map).bindPopup(popup, { maxHeight: 320 });
  });

  if (pins.length) {
    map.fitBounds(pins.map(function (pin) { return [pin.lat, pin.lng]; }), { padding: [40, 40], maxZoom: 14 });
  }
})();
