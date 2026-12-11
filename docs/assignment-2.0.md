# BinWise 2.0: assignment (from Aditya, 11 Dec 2026)


I want to transform BinWise into a professional, reliable, AI-powered waste sorting and sustainability platform, initially focused on New York City, with the potential to expand to universities, residential buildings and other cities.

Review the entire existing repository, architecture, deployed application, APIs, database, security, documentation and tests before making changes. Preserve existing working functionality and avoid unnecessary rebuilding.

## Phase 1: Technical audit

- Audit all frontend and backend functionality.
- Identify incomplete features, bugs, security issues and performance bottlenecks.
- Review AI model accuracy, API costs, rate limits and failure handling.
- Review all data sources and commercial licensing requirements.
- Establish baseline performance and accuracy measurements.
- Create a prioritized implementation checklist.

## Phase 2: AI waste recognition

Substantially improve the image recognition system.

- Identify multiple waste items in a single photograph.
- Highlight individual objects using numbered bounding boxes when supported by the model.
- Identify materials and packaging components.
- Separate mixed objects into individual disposal components, such as cups, lids, sleeves, wrappers and containers.
- Detect food contamination and remaining liquids where visually possible.
- Ask clarifying questions when the material cannot be reliably identified.
- Allow users to correct an incorrect classification.
- Provide honest uncertainty indicators.
- Never invent confidence percentages that the underlying model does not provide.
- Handle blurry images, poor lighting, irrelevant photographs and ambiguous objects.
- Compress images before upload without unnecessarily reducing recognition quality.
- Avoid storing photographs unless the user explicitly consents.

Create a structured result format rather than displaying unstructured AI-generated paragraphs.

## Phase 3: Verified waste-rule engine

Separate AI object identification from disposal-rule decisions.

The AI should identify the object and its likely materials. A structured, verified rules engine should determine how it must be disposed of under current NYC Department of Sanitation guidance.

Include:

- Paper and cardboard.
- Metal, glass and plastic.
- Compost and food scraps.
- General trash.
- Electronics.
- Batteries.
- Textiles.
- Special and hazardous waste.
- Bulky items.
- Medical and pharmaceutical waste.

For every classification, provide the appropriate disposal method, preparation instructions, exceptions, official source and date of verification.

When information is uncertain, ask the user to confirm the material or refer them to official guidance.

Do not allow the AI to invent sanitation regulations.

Create an administrative system for updating rules when official regulations change.

## Phase 4: Barcode scanning

Implement a working barcode scanner using the device camera.

Investigate suitable product databases and packaging information sources, including Open Food Facts.

- Retrieve product names and available packaging materials.
- Combine barcode information with image recognition where appropriate.
- Handle unknown or unsupported barcodes.
- Clearly distinguish verified packaging information from inferred information.
- Allow users to submit corrections.

Do not assume that every product database contains accurate or complete packaging information.

## Phase 5: Professional scanning interface

Redesign the scan workflow to feel like a native mobile application.

Include:

- Camera preview.
- Image capture and upload.
- Image cropping.
- Retake functionality.
- Multiple-item detection.
- Barcode scanning.
- Voice input.
- Text input.
- Clear processing states.
- Accessible error messages.
- Scan-another-item shortcut.

The result screen should display the identified item, relevant disposal bin, preparation steps, separated components, uncertainty, official rule source and nearby disposal options when needed.

Prioritize a quick answer over unnecessary explanation.

## Phase 6: Advanced waste search

Build a comprehensive searchable waste guide.

Support:

- Common item names.
- Brand and product names.
- Material names.
- Alternative names.
- Misspellings.
- Partial searches.
- Natural-language questions.
- Common packaging combinations.

Add autocomplete, synonyms, category filters, recent searches and frequently searched items.

Expand the verified waste guide to cover hundreds of genuinely distinct items.

Make the core guide usable offline without requiring an AI request.

Create automated search regression tests.

## Phase 7: Disposal-location map

Build a professional interactive map for nearby waste disposal.

Include verified locations for:

- Electronics recycling.
- Battery collection.
- Textile donation.
- Food scrap drop-offs.
- Special waste disposal.
- Donation centres.
- Other supported recycling facilities.

Display accepted materials, addresses, distance, operating hours where available, source and last update.

Add category filters, current-location support, map-based selection and directions.

Clearly distinguish verified opening hours from unavailable or outdated information.

Investigate optional integration with my NYC Transit Hub project so users can obtain transit and walking directions to disposal locations.

Do not introduce paid mapping services without approval.

## Phase 8: Collection calendar

Improve the existing DSNY collection schedule functionality.

- Support accurate address-based collection schedules.
- Distinguish garbage, recycling and compost collection.
- Display upcoming collection dates.
- Handle holidays and service disruptions where official information is available.
- Add calendar export.
- Add optional reminders.
- Allow multiple saved addresses.
- Clearly identify uncertain or unavailable schedules.

Do not infer collection schedules when official data is missing.

## Phase 9: University and campus mode

Develop a university-focused experience, starting with the ability to configure an NYU campus profile.

Include:

- Campus-specific waste rules.
- Residence hall profiles.
- Campus recycling locations.
- Dorm competitions.
- Sustainability challenges.
- Educational quizzes.
- Student organization teams.
- Aggregated sustainability dashboards.
- QR codes linking to location-specific sorting instructions.

Allow institutions to configure their own rules and facilities.

Do not imply an official partnership with NYU or any institution without authorization.

## Phase 10: Sustainability impact

Improve the impact dashboard.

Track:

- Items identified.
- Completed disposal actions reported by users.
- Frequently searched items.
- Sorting knowledge.
- Quiz accuracy.
- Learning progress.
- Participation streaks.

Clearly distinguish an item scanned from an item actually recycled.

Only calculate estimated waste diverted, carbon savings or environmental benefits using documented methodologies and appropriate assumptions.

Do not generate misleading environmental impact figures.

## Phase 11: Gamification and education

Expand the existing quiz system.

Include:

- Daily challenges.
- Beginner, intermediate and advanced levels.
- Timed sorting challenges.
- Image-based quizzes.
- Common recycling misconceptions.
- Personalized mistake review.
- Achievements.
- Optional team leaderboards.
- Educational explanations after each answer.

Use verified waste rules for all quiz answers.

Prevent obvious leaderboard manipulation and avoid exposing unnecessary personal information.

## Phase 12: Intelligent waste assistant

Improve the existing conversational assistant.

It should answer questions such as:

- Can I recycle a greasy pizza box?
- What should I do with an old laptop?
- Where can I dispose of batteries?
- When is my next compost pickup?
- Can I recycle this plastic container?
- Where is the nearest textile donation centre?

Ground answers in the verified rules database and actual location data.

Include official sources and clearly communicate uncertainty.

Prevent unsupported or unsafe disposal recommendations.

For dangerous materials, provide appropriate official disposal guidance rather than speculative instructions.

## Phase 13: Mobile application and PWA

Make BinWise feel like a professional mobile application.

- Home-screen installation.
- Responsive layouts.
- Native-style bottom navigation.
- Camera-first homepage.
- Safe-area support.
- Offline application shell.
- Offline waste guide.
- Cached recent searches.
- Fast loading.
- Session restoration.
- Clear network-error states.
- Accessible touch targets.

Test camera access on iPhone and Android browsers.

Document limitations of browser-based camera access, barcode scanning, notifications and offline functionality.

## Phase 14: Complete visual redesign

Create a consistent, premium sustainability-focused design system.

Use a refined green colour palette, neutral surfaces, modern typography, consistent icons and accessible contrast.

Replace unnecessary emojis with consistent vector icons while retaining useful visual cues.

Design the homepage around a prominent Scan an Item action, with Search, Barcode and Voice as alternatives.

Improve all screens:

- Homepage.
- Scanner.
- Recognition results.
- Waste guide.
- Search.
- Map.
- Collection calendar.
- AI assistant.
- Quiz.
- Impact dashboard.
- Leaderboards.
- Settings.
- Authentication.

Provide light and dark modes.

Keep the interface approachable and visually clean rather than overwhelming users with information.

## Phase 15: Accounts and personalization

Improve account management.

- Saved disposal searches.
- Favourite disposal locations.
- Multiple saved addresses.
- Collection preferences.
- Language preferences.
- Campus or residence profile.
- Optional team membership.
- Account synchronization.
- Data export.
- Account deletion.

Ensure the main waste-identification features work without requiring an account.

## Phase 16: Security and privacy

Audit the entire application.

Review authentication, password storage, authorization, session security, rate limiting, API keys, image uploads, file validation, input validation, database security, dependency vulnerabilities and Content Security Policy.

Prevent malicious uploads and excessive AI requests.

Remove unnecessary image metadata where appropriate.

Ensure photos and exact user locations are not unnecessarily retained in logs, analytics or third-party systems.

Verify the actual data-retention policies of the AI provider before making privacy promises.

Provide a clear privacy policy and terms-of-use draft.

## Phase 17: Performance and operating costs

Optimize image uploads, AI requests, caching, database queries, frontend assets and startup performance.

Use deterministic rules and cached answers where possible instead of making unnecessary AI requests.

Implement sensible request limits, retries and fallback behaviour.

Estimate the cost of supporting:

- 100 daily users.
- 1,000 daily users.
- 10,000 daily users.

Separate AI costs, hosting, database, maps and external services.

Do not purchase or activate paid services without my approval.

## Phase 18: Institutional dashboard

Create a configurable dashboard suitable for universities and residential buildings.

Include aggregated participation statistics, common sorting mistakes, educational campaign management, configurable locations, QR-code generation and downloadable reports.

Ensure institutions cannot access individual users' private search histories or location information without appropriate authorization and consent.

Design the architecture so multiple institutions can eventually use the platform independently.

## Phase 19: Comprehensive testing

Create a diverse test dataset covering at least 200 waste-identification and disposal scenarios.

Include:

- Clean recyclable items.
- Contaminated items.
- Mixed-material packaging.
- Food waste.
- Electronics.
- Batteries.
- Textiles.
- Hazardous materials.
- Ambiguous objects.
- Multiple items in one photograph.
- Blurry and irrelevant photographs.
- Unknown barcodes.
- Incorrect user descriptions.
- AI provider outages.
- Offline usage.
- Invalid addresses.
- Camera permission denial.
- Authentication and authorization.
- Mobile and desktop layouts.

Measure object-identification accuracy separately from disposal-rule accuracy.

Report actual results rather than claiming perfect accuracy.

Run automated tests, browser tests, accessibility checks and security regression tests before deployment.

## Phase 20: Delivery and documentation

Work in separate phases with clear commits and rollback capability.

Implement actual functionality rather than placeholder screens or fake buttons.

Provide before-and-after screenshots, test results, architecture documentation, API inventories, operating-cost estimates, licensing requirements and outstanding limitations.

Deploy stable, tested improvements to the existing production application.

Maintain a report distinguishing completed functionality, partially implemented features, simulated tests, real-world testing requirements and external blockers.

Do not stop after creating a plan. Implement as much of the assignment as is technically feasible while preserving existing functionality.

The final objective is to make BinWise a reliable, attractive, camera-first waste sorting platform that people can genuinely use in their daily lives and that universities or residential institutions could eventually adopt.