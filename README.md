# Affiliate Auto Studio

<div align="center">

**Create smarter. Edit less. Publish more.**

![Architecture](https://img.shields.io/badge/Architecture-Offline_First-16A34A?style=flat-square)
![Editing](https://img.shields.io/badge/Editing-AI_Assisted-7C3AED?style=flat-square)
![Processing](https://img.shields.io/badge/Processing-Local-2563EB?style=flat-square)
![Platform](https://img.shields.io/badge/Platform-Windows-0284C7?style=flat-square)
![Status](https://img.shields.io/badge/Status-Active_Development-D97706?style=flat-square)

Studio automasi produksi video affiliate berbasis AI yang mengubah video mentah menjadi konten siap publikasi secara cerdas, praktis, dan offline-first.

</div>

---

## Overview

Affiliate Auto Studio (AAS) merupakan aplikasi editing video berbasis web lokal yang dirancang untuk membantu content creator mempercepat produksi konten affiliate.

Aplikasi menggabungkan AI lokal dan rule-based editing automation untuk menyederhanakan proses produksi video tanpa memerlukan layanan editing cloud, API AI berbayar, maupun langganan aplikasi editing.

Seluruh proses editing, transkripsi, dan rendering dijalankan pada perangkat pengguna.

## Key Features

| Feature | Description |
|---|---|
| Smart Auto Cut | Pemotongan bagian hening secara otomatis. |
| Smart Visual Direction | Contextual zoom, opening hook, dan visual direction. |
| Smart Audio & Color | Normalisasi audio dan pengolahan warna video. |
| AI Speech-to-Text | Transkripsi lokal menggunakan Faster Whisper dengan word timestamps. |
| Unified Subtitle Studio | Review, koreksi, styling, preset, dan animasi subtitle. |
| Smart Thumbnail | Pembuatan cover video dengan template visual. |
| Smart Caption | Rekomendasi caption affiliate dan hashtag. |
| Editing Framework | Dukungan framework AIDA, PAS, dan BAB. |
| Editing Profile | Profil editing untuk berbagai gaya konten. |
| Automated Rendering | Rendering video secara otomatis menggunakan FFmpeg. |
| Project Management | Riwayat project, review, re-edit, dan re-render. |
| Multi-device Access | Akses workspace melalui browser perangkat yang terhubung dan diizinkan. |
| Personalized Workspace | Dark mode, light mode, dan pilihan accent color. |
| Update Management | Distribusi patch dengan mekanisme backup dan rollback. |

## Production Workflow

```mermaid
flowchart TD
    A[Upload Raw Video] --> B[Project Configuration]
    B --> C[Smart Preprocessing]
    C --> D[AI Transcription]
    D --> E[Subtitle Review]
    E --> F[Subtitle and VVisual Studio]
    F --> G[Final Rendering]
    G --> H[Export Workspace]
    H --> I[Thumbnail and Caption]
    I --> J[Ready to Publish]

Technology Stack

Frontend





Backend





AI & Media Processing








Architecture

flowchart TD
    A[React and TypeScript] --> B[FastAPI]
    B <--> C[(SQLite)]
    B --> D[Editing Engine]
    D --> E[FFmpeg]
    D --> F[Faster Whisper]
    D --> G[Rule-based Creative Direction]
    E --> H[Rendering Pipeline]
    F --> H
    G --> H
    H --> I[Final MP4]

Affiliate Auto Studio menggunakan arsitektur hybrid yang menggabungkan:

Local AI inference

Rule-based editing automation

CPU-based media processing

Local database

Browser-based workspace

Core Principles

Offline First: Proses editing tidak bergantung pada koneksi internet setelah dependency dan model tersedia.

Local Processing: Pemrosesan media dilakukan pada perangkat pengguna.

Privacy Focused: Video dan data project disimpan secara lokal.

Subscription Free: Tidak memerlukan langganan layanan editing atau API AI berbayar.

Automation First: Mengurangi pekerjaan editing yang repetitif.

Simple by Design: Mengutamakan workflow praktis tanpa kompleksitas editor video konvensional.

System Requirements

Component

Requirement

Operating System

Windows

Python

3.12 recommended

Node.js

22 / 24 LTS

Media Engine

FFmpeg full build

Database

SQLite

AI Inference

CPU INT8

Internet

Initial setup and model download

Kapasitas RAM dan penyimpanan yang dibutuhkan bergantung pada ukuran model AI, durasi video, serta jumlah project dan hasil rendering.

Getting Started

1. Install prerequisites

winget install -e --id Python.Python.3.12
winget install -e --id Gyan.FFmpeg
winget install -e --id OpenJS.NodeJS.LTS

2. Clone repository

git clone https://github.com/USERNAME/affiliate-auto-studio.git
cd affiliate-auto-studio

3. Setup application

.\setup.bat

4. Download AI model

Jika model belum tersedia:

.\download-model.bat base

5. Start application

.\start.bat

Buka alamat aplikasi yang ditampilkan pada terminal melalui browser.

AI Models

Model

Resource Usage

Description

Tiny

Low

Model ringan untuk perangkat terbatas.

Base

Moderate

Keseimbangan kecepatan dan kebutuhan resource.

Small

Higher

Potensi akurasi transkripsi lebih baik.

Model AI tidak disertakan dalam repository dan diunduh secara terpisah.

Export Specification

Property

Specification

Format

MP4

Aspect Ratio

9:16

Resolution

1080 × 1920

Frame Rate

30 FPS

Video Codec

H.264

Audio Codec

AAC

Audio Sample Rate

48 kHz

Output dirancang untuk kebutuhan konten video pendek, khususnya Shopee Affiliate dan platform sejenis.

Project Structure

affiliate-auto-studio/
├── backend/
├── docs/
├── engine/
├── frontend/
├── motion-templates/
├── tests/
├── tools/
├── .gitignore
├── CHANGELOG.md
├── README.md
├── requirements.txt
├── download-model.bat
├── setup-sharing-face.bat
├── setup-smart-thumbnail.bat
├── setup.bat
├── start.bat
└── visual_templates.json

Folder model, database, project pengguna, musik, log, backup, dan hasil rendering dikelola secara lokal serta tidak disertakan dalam repository.

Development

Backend

.venv\Scripts\python.exe -m backend.launch

Frontend

cd frontend
npm install
npm run dev

Production Build

cd frontend
npm run build

Documentation

Dokumentasi teknis tersedia pada direktori docs/.

Riwayat pengembangan dan perubahan versi tersedia pada CHANGELOG.md.

Roadmap

Local Editing Engine

AI Speech-to-Text

Smart Auto Cut

Smart Visual Direction

Smart Audio & Color

Smart Thumbnail

Unified Subtitle Studio

Smart Caption Generator

Multi-device Access

Storage Management & Auto Cleanup

Performance Optimization

Improved Editing Intelligence

Project Status

Active Development

Affiliate Auto Studio dikembangkan secara bertahap dengan fokus pada stabilitas, kualitas hasil editing, efisiensi resource, dan kemudahan penggunaan.

<div align="center">

Affiliate Auto Studio

Create smarter. Edit less. Publish more.

</div>