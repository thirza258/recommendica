"""
URL configuration for recommendica project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
"""
from django.contrib import admin
from django.urls import path, include
from django.http import HttpResponse
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

ROBOTS_TXT_CONTENT = """# ==============================================================================
# Recommendica — Robots Exclusion Protocol
# https://recommendica.nevatal.id/
# ==============================================================================

# Search Engine Crawlers (Google, Bing, DuckDuckGo, Apple, Yandex, Baidu, etc.)
User-agent: Googlebot
User-agent: Googlebot-Image
User-agent: Googlebot-News
User-agent: Bingbot
User-agent: Slurp
User-agent: DuckDuckBot
User-agent: Baiduspider
User-agent: YandexBot
User-agent: Applebot
User-agent: msnbot
User-agent: Qwantify
Allow: /
Allow: /courses
Allow: /write
Allow: /assets/
Allow: /favicon.svg
Allow: /og-image.png
Allow: /apple-touch-icon.png
Allow: /icon-512.png
Allow: /site.webmanifest
Allow: /sitemap.xml
Allow: /sitemap-courses.xml
Allow: /sitemap-topics.xml
Allow: /sitemap-index.xml
Disallow: /api/
Disallow: /admin/
Disallow: /schema/
Disallow: /docs/

# AI Search & Discovery Agents (OpenAI, Anthropic, Perplexity, Cohere, etc.)
User-agent: GPTBot
User-agent: ChatGPT-User
User-agent: ClaudeBot
User-agent: Claude-Web
User-agent: PerplexityBot
User-agent: CCBot
User-agent: Google-Extended
User-agent: cohere-ai
User-agent: Omgilibot
User-agent: FacebookBot
Content-Signal: ai-train=yes, search=yes, ai-input=yes
Allow: /
Allow: /courses
Allow: /write
Disallow: /api/
Disallow: /admin/
Disallow: /schema/
Disallow: /docs/

# Default policy for all crawlers
User-agent: *
Content-Signal: ai-train=yes, search=yes, ai-input=yes
Allow: /
Allow: /courses
Allow: /write
Allow: /assets/
Allow: /favicon.svg
Allow: /og-image.png
Allow: /apple-touch-icon.png
Allow: /icon-512.png
Allow: /site.webmanifest
Allow: /sitemap.xml
Allow: /sitemap-courses.xml
Allow: /sitemap-topics.xml
Allow: /sitemap-index.xml
Disallow: /api/
Disallow: /admin/
Disallow: /schema/
Disallow: /docs/

# Sitemap & Host
Sitemap: https://recommendica.nevatal.id/sitemap.xml
Sitemap: https://recommendica.nevatal.id/sitemap-courses.xml
Sitemap: https://recommendica.nevatal.id/sitemap-topics.xml
Sitemap: https://recommendica.nevatal.id/sitemap-index.xml
Host: https://recommendica.nevatal.id
"""

SITEMAP_XML_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"
        xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <!-- ── Core Application & Landing ──────────────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Recommendica — Grounded Research Paper Recommendations</image:title>
      <image:caption>Find research papers that answer your question with grounded AI recommendations and faithfulness scoring.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.9</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Search Research Papers — Recommendica</image:title>
      <image:caption>Query research papers and live arXiv literature with AI relevance grading and verified citations.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.9</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Research Courses &amp; Literature Discovery Tutorials — Recommendica</image:title>
      <image:caption>Free, self-paced research courses on research questions, systematic reviews, statistics, paper reading, academic writing, LaTeX, publishing, and responsible AI use.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/write</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/write" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/write" />
    <lastmod>2026-10-26T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Write a Research Paper — LaTeX &amp; Visual Paper Editor — Recommendica</image:title>
      <image:caption>Free paper editor with live LaTeX math, citations, cross-references, IEEE and APA templates, and PDF or LaTeX export.</image:caption>
    </image:image>
  </url>

  <!-- ── Informational & Architecture Sections ─────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/disciplines</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/disciplines" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/disciplines" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Curated Scientific Disciplines — Recommendica</image:title>
      <image:caption>Peer-reviewed literature and preprints across AI, biomedicine, physics, climate science, neuroscience, and economics.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/methodology</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/methodology" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/methodology" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.8</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Four-Stage Grounded Retrieval Pipeline — Recommendica</image:title>
      <image:caption>Architecture detailing multi-vector query expansion, autonomous relevance filtration, clustered synthesis, and claim verification.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/evidence-demo</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/evidence-demo" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/evidence-demo" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.8</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Interactive Evidence Inspector &amp; Synthesis Demo — Recommendica</image:title>
      <image:caption>Sample inquiry synthesis, claim-level grounding audit, and graded candidate paper evidence.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/comparison</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/comparison" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/comparison" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/faq</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/faq" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/faq" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>

  <!-- ── Scientific Disciplines (6 Domains) ────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/topics/ai-systems</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/ai-systems" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/ai-systems" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Artificial Intelligence &amp; Machine Learning Literature — Recommendica</image:title>
      <image:caption>Scaling laws, sparse mixture-of-experts, retrieval-augmented grounding, and alignment algorithms.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/biomedicine</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/biomedicine" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/biomedicine" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Biomedicine &amp; Genomics Research — Recommendica</image:title>
      <image:caption>Single-cell transcriptomics, CRISPR gene editing, mRNA delivery mechanisms, and targeted therapeutics.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/climate-energy</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/climate-energy" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/climate-energy" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Climate &amp; Energy Systems Research — Recommendica</image:title>
      <image:caption>Direct air carbon capture, perovskite photovoltaics, solid-state battery electrolytes, and grid modeling.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/physics-materials</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/physics-materials" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/physics-materials" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Physics &amp; Quantum Materials Research — Recommendica</image:title>
      <image:caption>Topological superconductivity, neutral atom quantum processors, high-entropy alloys, and photonics.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/neuroscience</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/neuroscience" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/neuroscience" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Neuroscience &amp; Cognition Research — Recommendica</image:title>
      <image:caption>Neural decoding, cortical microcircuit modeling, hippocampal replay, and synaptic plasticity.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/economics-quant</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/economics-quant" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/economics-quant" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Economics &amp; Social Science Research — Recommendica</image:title>
      <image:caption>Causal inference with synthetic controls, algorithmic mechanism design, and high-frequency econometrics.</image:caption>
    </image:image>
  </url>

  <!-- ── Curated Research Inquiries ────────────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/search?q=scaling-laws-sparse-mixture-of-experts</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=scaling-laws-sparse-mixture-of-experts" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=scaling-laws-sparse-mixture-of-experts" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=retrieval-augmented-architectures-hallucination-mitigation</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=retrieval-augmented-architectures-hallucination-mitigation" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=retrieval-augmented-architectures-hallucination-mitigation" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=sample-efficiency-reinforcement-learning-human-feedback</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=sample-efficiency-reinforcement-learning-human-feedback" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=sample-efficiency-reinforcement-learning-human-feedback" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=crispr-cas9-off-target-reduction-prime-editing</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=crispr-cas9-off-target-reduction-prime-editing" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=crispr-cas9-off-target-reduction-prime-editing" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=lipid-nanoparticle-mrna-delivery-efficiency</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=lipid-nanoparticle-mrna-delivery-efficiency" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=lipid-nanoparticle-mrna-delivery-efficiency" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=single-cell-rna-sequencing-batch-effect-correction</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=single-cell-rna-sequencing-batch-effect-correction" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=single-cell-rna-sequencing-batch-effect-correction" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=direct-air-carbon-capture-thermodynamic-limits</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=direct-air-carbon-capture-thermodynamic-limits" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=direct-air-carbon-capture-thermodynamic-limits" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=perovskite-photovoltaic-cell-stability-capping-layers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=perovskite-photovoltaic-cell-stability-capping-layers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=perovskite-photovoltaic-cell-stability-capping-layers" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=solid-state-battery-electrolytes-lithium-conductivity</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=solid-state-battery-electrolytes-lithium-conductivity" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=solid-state-battery-electrolytes-lithium-conductivity" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=nickelate-heterostructures-unconventional-superconductivity</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=nickelate-heterostructures-unconventional-superconductivity" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=nickelate-heterostructures-unconventional-superconductivity" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=surface-code-quantum-error-correction-thresholds</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=surface-code-quantum-error-correction-thresholds" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=surface-code-quantum-error-correction-thresholds" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=2d-transition-metal-dichalcogenides-phase-transitions</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=2d-transition-metal-dichalcogenides-phase-transitions" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=2d-transition-metal-dichalcogenides-phase-transitions" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=hippocampal-replay-memory-consolidation-non-rem-sleep</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=hippocampal-replay-memory-consolidation-non-rem-sleep" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=hippocampal-replay-memory-consolidation-non-rem-sleep" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=neural-decoding-motor-cortex-prostheses-accuracy</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=neural-decoding-motor-cortex-prostheses-accuracy" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=neural-decoding-motor-cortex-prostheses-accuracy" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=biologically-plausible-credit-assignment-spiking-networks</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=biologically-plausible-credit-assignment-spiking-networks" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=biologically-plausible-credit-assignment-spiking-networks" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=synthetic-controls-staggered-treatment-adoption</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=synthetic-controls-staggered-treatment-adoption" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=synthetic-controls-staggered-treatment-adoption" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=incentive-compatible-automated-market-makers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=incentive-compatible-automated-market-makers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=incentive-compatible-automated-market-makers" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=algorithmic-collusion-multi-agent-pricing-models</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=algorithmic-collusion-multi-agent-pricing-models" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=algorithmic-collusion-multi-agent-pricing-models" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=climate-change-and-public-health</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=climate-change-and-public-health" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=climate-change-and-public-health" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>

  <!-- ── Course 1: Create your first research project ───────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/research-question</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/research-question" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/research-question" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/literature-review</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/literature-review" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/literature-review" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/research-design</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/research-design" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/research-design" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/project-proposal</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/project-proposal" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/project-proposal" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/research-ethics</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/research-ethics" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/research-ethics" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/hypothesis-or-not</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/hypothesis-or-not" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/hypothesis-or-not" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 2: Do research, step by step ────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/plan-and-pilot</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/plan-and-pilot" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/plan-and-pilot" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/collect-and-organize</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/collect-and-organize" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/collect-and-organize" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/analyze-and-interpret</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/analyze-and-interpret" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/analyze-and-interpret" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/write-and-share</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/write-and-share" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/write-and-share" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/qualitative-evidence</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/qualitative-evidence" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/qualitative-evidence" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/reproducible-analysis</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/reproducible-analysis" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/reproducible-analysis" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 3: Get started with Recommendica ────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/first-search</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/first-search" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/first-search" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/understand-answers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/understand-answers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/understand-answers" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/inspect-sources</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/inspect-sources" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/inspect-sources" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/refine-search</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/refine-search" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/refine-search" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/write-your-paper</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/write-your-paper" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/write-your-paper" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/export-and-share</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/export-and-share" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/export-and-share" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 4: Read research with confidence ────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/map-the-paper</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/map-the-paper" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/map-the-paper" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/evaluate-methods</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/evaluate-methods" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/evaluate-methods" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/interpret-results</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/interpret-results" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/interpret-results" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/notes-and-citations</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/notes-and-citations" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/notes-and-citations" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/question-the-numbers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/question-the-numbers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/question-the-numbers" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/venue-and-version</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/venue-and-version" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/venue-and-version" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 5: Review the literature systematically ─────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/choose-review-type</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/choose-review-type" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/choose-review-type" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/review-protocol</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/review-protocol" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/review-protocol" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/search-strategy</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/search-strategy" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/search-strategy" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/screening</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/screening" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/screening" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/extract-and-appraise</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/extract-and-appraise" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/extract-and-appraise" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/synthesize-and-report</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/synthesize-and-report" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/synthesize-and-report" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 6: Make sense of statistics ─────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/describe-data</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/describe-data" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/describe-data" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/samples-and-uncertainty</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/samples-and-uncertainty" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/samples-and-uncertainty" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/p-values</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/p-values" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/p-values" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/effect-size-and-power</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/effect-size-and-power" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/effect-size-and-power" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/correlation-and-regression</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/correlation-and-regression" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/correlation-and-regression" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/analysis-pitfalls</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/analysis-pitfalls" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/analysis-pitfalls" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 7: Write a research paper ───────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/one-message</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/one-message" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/one-message" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/write-introduction</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/write-introduction" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/write-introduction" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/methods-and-results</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/methods-and-results" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/methods-and-results" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/discussion-and-limitations</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/discussion-and-limitations" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/discussion-and-limitations" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/title-and-abstract</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/title-and-abstract" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/title-and-abstract" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/edit-for-readers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/edit-for-readers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/edit-for-readers" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 8: Write papers in LaTeX ────────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-anatomy</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-anatomy" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-anatomy" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-math</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-math" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-math" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-figures-tables</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-figures-tables" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-figures-tables" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-citations</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-citations" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-citations" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-import</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-import" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-import" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-troubleshooting</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-troubleshooting" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-troubleshooting" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 9: Publish and share your research ──────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/choose-a-venue</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/choose-a-venue" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/choose-a-venue" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/prepare-submission</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/prepare-submission" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/prepare-submission" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/authorship-and-credit</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/authorship-and-credit" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/authorship-and-credit" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/peer-review-process</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/peer-review-process" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/peer-review-process" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/respond-to-reviewers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/respond-to-reviewers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/respond-to-reviewers" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/open-access-and-sharing</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/open-access-and-sharing" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/open-access-and-sharing" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 10: Use AI responsibly in research ──────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/match-tool-to-task</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/match-tool-to-task" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/match-tool-to-task" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/verify-ai-output</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/verify-ai-output" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/verify-ai-output" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/protect-confidential-data</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/protect-confidential-data" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/protect-confidential-data" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/disclose-ai-use</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/disclose-ai-use" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/disclose-ai-use" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/ai-in-methods</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/ai-in-methods" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/ai-in-methods" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/bias-and-originality</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/bias-and-originality" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/bias-and-originality" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
</urlset>
"""

SITEMAP_COURSES_XML_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"
        xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <!-- ── Course Catalog ────────────────────────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.9</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Research Courses &amp; Literature Discovery Tutorials — Recommendica</image:title>
      <image:caption>Free, self-paced research courses on research questions, systematic reviews, statistics, paper reading, academic writing, LaTeX, publishing, and responsible AI use.</image:caption>
    </image:image>
  </url>

  <!-- ── Course 1: Create your first research project ───────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/research-question</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/research-question" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/research-question" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/literature-review</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/literature-review" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/literature-review" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/research-design</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/research-design" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/research-design" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/project-proposal</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/project-proposal" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/project-proposal" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/research-ethics</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/research-ethics" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/research-ethics" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/create-research/hypothesis-or-not</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/create-research/hypothesis-or-not" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/create-research/hypothesis-or-not" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 2: Do research, step by step ────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/plan-and-pilot</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/plan-and-pilot" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/plan-and-pilot" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/collect-and-organize</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/collect-and-organize" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/collect-and-organize" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/analyze-and-interpret</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/analyze-and-interpret" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/analyze-and-interpret" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/write-and-share</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/write-and-share" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/write-and-share" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/qualitative-evidence</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/qualitative-evidence" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/qualitative-evidence" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/research-step-by-step/reproducible-analysis</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/research-step-by-step/reproducible-analysis" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/research-step-by-step/reproducible-analysis" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 3: Get started with Recommendica ────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/first-search</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/first-search" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/first-search" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/understand-answers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/understand-answers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/understand-answers" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/inspect-sources</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/inspect-sources" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/inspect-sources" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/refine-search</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/refine-search" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/refine-search" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/write-your-paper</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/write-your-paper" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/write-your-paper" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/website-tutorial/export-and-share</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/website-tutorial/export-and-share" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/website-tutorial/export-and-share" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 4: Read research with confidence ────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/map-the-paper</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/map-the-paper" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/map-the-paper" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/evaluate-methods</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/evaluate-methods" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/evaluate-methods" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/interpret-results</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/interpret-results" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/interpret-results" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/notes-and-citations</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/notes-and-citations" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/notes-and-citations" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/question-the-numbers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/question-the-numbers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/question-the-numbers" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/read-research/venue-and-version</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/read-research/venue-and-version" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/read-research/venue-and-version" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 5: Review the literature systematically ─────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/choose-review-type</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/choose-review-type" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/choose-review-type" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/review-protocol</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/review-protocol" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/review-protocol" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/search-strategy</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/search-strategy" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/search-strategy" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/screening</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/screening" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/screening" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/extract-and-appraise</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/extract-and-appraise" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/extract-and-appraise" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/systematic-review/synthesize-and-report</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/systematic-review/synthesize-and-report" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/systematic-review/synthesize-and-report" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 6: Make sense of statistics ─────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/describe-data</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/describe-data" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/describe-data" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/samples-and-uncertainty</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/samples-and-uncertainty" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/samples-and-uncertainty" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/p-values</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/p-values" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/p-values" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/effect-size-and-power</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/effect-size-and-power" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/effect-size-and-power" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/correlation-and-regression</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/correlation-and-regression" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/correlation-and-regression" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/statistics-essentials/analysis-pitfalls</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/statistics-essentials/analysis-pitfalls" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/statistics-essentials/analysis-pitfalls" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 7: Write a research paper ───────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/one-message</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/one-message" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/one-message" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/write-introduction</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/write-introduction" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/write-introduction" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/methods-and-results</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/methods-and-results" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/methods-and-results" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/discussion-and-limitations</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/discussion-and-limitations" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/discussion-and-limitations" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/title-and-abstract</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/title-and-abstract" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/title-and-abstract" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/write-paper/edit-for-readers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/write-paper/edit-for-readers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/write-paper/edit-for-readers" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 8: Write papers in LaTeX ────────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-anatomy</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-anatomy" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-anatomy" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-math</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-math" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-math" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-figures-tables</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-figures-tables" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-figures-tables" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-citations</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-citations" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-citations" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-import</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-import" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-import" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/latex-essentials/latex-troubleshooting</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-troubleshooting" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/latex-essentials/latex-troubleshooting" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 9: Publish and share your research ──────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/choose-a-venue</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/choose-a-venue" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/choose-a-venue" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/prepare-submission</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/prepare-submission" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/prepare-submission" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/authorship-and-credit</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/authorship-and-credit" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/authorship-and-credit" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/peer-review-process</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/peer-review-process" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/peer-review-process" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/respond-to-reviewers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/respond-to-reviewers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/respond-to-reviewers" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/publish-research/open-access-and-sharing</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/publish-research/open-access-and-sharing" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/publish-research/open-access-and-sharing" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>

  <!-- ── Course 10: Use AI responsibly in research ──────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/match-tool-to-task</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/match-tool-to-task" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/match-tool-to-task" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/verify-ai-output</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/verify-ai-output" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/verify-ai-output" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/protect-confidential-data</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/protect-confidential-data" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/protect-confidential-data" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/disclose-ai-use</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/disclose-ai-use" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/disclose-ai-use" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/ai-in-methods</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/ai-in-methods" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/ai-in-methods" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/courses/ai-in-research/bias-and-originality</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/courses/ai-in-research/bias-and-originality" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/courses/ai-in-research/bias-and-originality" />
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
</urlset>
"""

SITEMAP_TOPICS_XML_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"
        xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <!-- ── Scientific Disciplines Hub ────────────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/disciplines</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/disciplines" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/disciplines" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Scientific Disciplines &amp; Research Taxonomies — Recommendica</image:title>
      <image:caption>Explore research papers across AI, biomedicine, climate systems, quantum physics, neuroscience, and quantitative economics.</image:caption>
    </image:image>
  </url>

  <!-- ── Domain Taxonomies (6 Disciplines) ─────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/topics/ai-systems</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/ai-systems" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/ai-systems" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Artificial Intelligence &amp; Machine Learning Literature — Recommendica</image:title>
      <image:caption>Scaling laws, sparse mixture-of-experts, retrieval-augmented grounding, and alignment algorithms.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/biomedicine</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/biomedicine" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/biomedicine" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Biomedicine &amp; Genomics Research — Recommendica</image:title>
      <image:caption>Single-cell transcriptomics, CRISPR gene editing, mRNA delivery mechanisms, and targeted therapeutics.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/climate-energy</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/climate-energy" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/climate-energy" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Climate &amp; Energy Systems Research — Recommendica</image:title>
      <image:caption>Direct air carbon capture, perovskite photovoltaics, solid-state battery electrolytes, and grid modeling.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/physics-materials</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/physics-materials" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/physics-materials" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Physics &amp; Quantum Materials Research — Recommendica</image:title>
      <image:caption>Topological superconductivity, neutral atom quantum processors, high-entropy alloys, and photonics.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/neuroscience</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/neuroscience" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/neuroscience" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Neuroscience &amp; Cognition Research — Recommendica</image:title>
      <image:caption>Neural decoding, cortical microcircuit modeling, hippocampal replay, and synaptic plasticity.</image:caption>
    </image:image>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/topics/economics-quant</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/topics/economics-quant" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/topics/economics-quant" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.85</priority>
    <image:image>
      <image:loc>https://recommendica.nevatal.id/og-image.png</image:loc>
      <image:title>Economics &amp; Social Science Research — Recommendica</image:title>
      <image:caption>Causal inference with synthetic controls, algorithmic mechanism design, and high-frequency econometrics.</image:caption>
    </image:image>
  </url>

  <!-- ── Curated Research Inquiries ────────────────────────────────────── -->
  <url>
    <loc>https://recommendica.nevatal.id/search?q=scaling-laws-sparse-mixture-of-experts</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=scaling-laws-sparse-mixture-of-experts" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=scaling-laws-sparse-mixture-of-experts" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=retrieval-augmented-architectures-hallucination-mitigation</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=retrieval-augmented-architectures-hallucination-mitigation" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=retrieval-augmented-architectures-hallucination-mitigation" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=sample-efficiency-reinforcement-learning-human-feedback</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=sample-efficiency-reinforcement-learning-human-feedback" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=sample-efficiency-reinforcement-learning-human-feedback" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=crispr-cas9-off-target-reduction-prime-editing</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=crispr-cas9-off-target-reduction-prime-editing" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=crispr-cas9-off-target-reduction-prime-editing" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=lipid-nanoparticle-mrna-delivery-efficiency</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=lipid-nanoparticle-mrna-delivery-efficiency" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=lipid-nanoparticle-mrna-delivery-efficiency" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=single-cell-rna-sequencing-batch-effect-correction</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=single-cell-rna-sequencing-batch-effect-correction" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=single-cell-rna-sequencing-batch-effect-correction" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=direct-air-carbon-capture-thermodynamic-limits</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=direct-air-carbon-capture-thermodynamic-limits" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=direct-air-carbon-capture-thermodynamic-limits" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=perovskite-photovoltaic-cell-stability-capping-layers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=perovskite-photovoltaic-cell-stability-capping-layers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=perovskite-photovoltaic-cell-stability-capping-layers" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=solid-state-battery-electrolytes-lithium-conductivity</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=solid-state-battery-electrolytes-lithium-conductivity" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=solid-state-battery-electrolytes-lithium-conductivity" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=nickelate-heterostructures-unconventional-superconductivity</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=nickelate-heterostructures-unconventional-superconductivity" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=nickelate-heterostructures-unconventional-superconductivity" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=surface-code-quantum-error-correction-thresholds</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=surface-code-quantum-error-correction-thresholds" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=surface-code-quantum-error-correction-thresholds" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=2d-transition-metal-dichalcogenides-phase-transitions</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=2d-transition-metal-dichalcogenides-phase-transitions" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=2d-transition-metal-dichalcogenides-phase-transitions" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=hippocampal-replay-memory-consolidation-non-rem-sleep</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=hippocampal-replay-memory-consolidation-non-rem-sleep" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=hippocampal-replay-memory-consolidation-non-rem-sleep" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=neural-decoding-motor-cortex-prostheses-accuracy</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=neural-decoding-motor-cortex-prostheses-accuracy" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=neural-decoding-motor-cortex-prostheses-accuracy" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=biologically-plausible-credit-assignment-spiking-networks</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=biologically-plausible-credit-assignment-spiking-networks" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=biologically-plausible-credit-assignment-spiking-networks" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=synthetic-controls-staggered-treatment-adoption</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=synthetic-controls-staggered-treatment-adoption" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=synthetic-controls-staggered-treatment-adoption" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=incentive-compatible-automated-market-makers</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=incentive-compatible-automated-market-makers" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=incentive-compatible-automated-market-makers" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=algorithmic-collusion-multi-agent-pricing-models</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=algorithmic-collusion-multi-agent-pricing-models" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=algorithmic-collusion-multi-agent-pricing-models" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
  <url>
    <loc>https://recommendica.nevatal.id/search?q=climate-change-and-public-health</loc>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://recommendica.nevatal.id/search?q=climate-change-and-public-health" />
    <xhtml:link rel="alternate" hreflang="en" href="https://recommendica.nevatal.id/search?q=climate-change-and-public-health" />
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.75</priority>
  </url>
</urlset>
"""

SITEMAP_INDEX_XML_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap>
    <loc>https://recommendica.nevatal.id/sitemap.xml</loc>
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
  </sitemap>
  <sitemap>
    <loc>https://recommendica.nevatal.id/sitemap-courses.xml</loc>
    <lastmod>2026-11-09T00:00:00+00:00</lastmod>
  </sitemap>
  <sitemap>
    <loc>https://recommendica.nevatal.id/sitemap-topics.xml</loc>
    <lastmod>2026-09-18T00:00:00+00:00</lastmod>
  </sitemap>
</sitemapindex>
"""

def robots_txt_view(request):
    return HttpResponse(ROBOTS_TXT_CONTENT, content_type="text/plain; charset=utf-8")

def sitemap_xml_view(request):
    return HttpResponse(SITEMAP_XML_CONTENT, content_type="application/xml; charset=utf-8")

def sitemap_courses_xml_view(request):
    return HttpResponse(SITEMAP_COURSES_XML_CONTENT, content_type="application/xml; charset=utf-8")

def sitemap_topics_xml_view(request):
    return HttpResponse(SITEMAP_TOPICS_XML_CONTENT, content_type="application/xml; charset=utf-8")

def sitemap_index_xml_view(request):
    return HttpResponse(SITEMAP_INDEX_XML_CONTENT, content_type="application/xml; charset=utf-8")

urlpatterns = [
    path("robots.txt", robots_txt_view, name="robots-txt"),
    path("sitemap.xml", sitemap_xml_view, name="sitemap-xml"),
    path("sitemap-courses.xml", sitemap_courses_xml_view, name="sitemap-courses-xml"),
    path("sitemap-topics.xml", sitemap_topics_xml_view, name="sitemap-topics-xml"),
    path("sitemap-index.xml", sitemap_index_xml_view, name="sitemap-index-xml"),
    path("admin/", admin.site.urls),
    path("api/v1/", include("airecommender.urls"), name="api-v1"),
    path("api/v1/", include("research_platform.urls"), name="research-platform-api"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "docs/",
        SpectacularSwaggerView.as_view(
            template_name="swagger-ui.html", url_name="schema"
        ),
        name="swagger-ui",
    ),    
]
