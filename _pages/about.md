---
permalink: /
title: "Bridge Monster"
author_profile: true
redirect_from: 
  - /about/
  - /about.html
---

Celebrating the beauty of bridges. By [Dr Matthew Chuo](https://www.linkedin.com/in/matthewchuo).

{% assign bridges = site.posts | where_exp: "post", "post.bridge" %}
{% if bridges.size > 0 %}
{% include bridge-search.html folded=true %}

## Latest bridge

{% assign named = bridges | where_exp: "post", "post.bridge.name or post.bridge.type" %}
{% include bridge-feature.html post=named.first %}

[See all {{ bridges.size }} bridge posts](/bridges/){: .btn} [Show me a random bridge](/random/){: .btn}

## Bridges on the map

{% include bridge-map.html bridges=bridges %}
{% else %}
_More information coming soon_
{% endif %}
