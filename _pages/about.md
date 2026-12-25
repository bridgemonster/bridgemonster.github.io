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
{% include bridge-map.html bridges=bridges %}

## Latest bridges

{% include bridge-cards.html bridges=bridges limit=6 %}

[All bridges](/bridges/)
{% else %}
_More information coming soon_
{% endif %}
