// Fixed values used across the app.

export const MAX_IMAGE_SIDE = 1024;
export const JPEG_QUALITY = 0.8;
export const MAX_HISTORY = 30;
export const STATE_KEY = "binwise_state_v2";
export const SETTINGS_KEY = "binwise_settings_v2";
export const DAY_MS = 24 * 60 * 60 * 1000;
export const LOW_CONFIDENCE = 60;
export const MIN_TEXT_SCALE = 100;
export const MAX_TEXT_SCALE = 200;
export const TEXT_SCALE_STEP = 10;
export const CAPTION_LINGER_MS = 1500;
export const TOAST_MS = 3500;

// Speech (TTS + voice input) locale for each language code
export const SPEECH_LOCALES = {
  en: "en-US", es: "es-US", zh: "zh-CN", ru: "ru-RU", bn: "bn-IN", ht: "fr-HT",
  ko: "ko-KR", ar: "ar-SA", fr: "fr-FR", hi: "hi-IN", mr: "mr-IN",
};
export const RTL_LANGUAGES = ["ar"];

// Each bin: color, icon, a pattern class (so color is never the only cue) and a vibration pattern
// (so deaf / hard-of-hearing users and screen-off users can feel the result).
export const BINS = {
  BLUE_RECYCLING:  { color: "#1764d6", icon: "🥫", pattern: "pat-dots",    vibrate: [80],                diverted: true },
  GREEN_PAPER:     { color: "#23843a", icon: "📦", pattern: "pat-lines",   vibrate: [80, 60, 80],        diverted: true },
  BROWN_COMPOST:   { color: "#8a5426", icon: "🍂", pattern: "pat-waves",   vibrate: [200],               diverted: true },
  TRASH:           { color: "#383d44", icon: "🗑️", pattern: "pat-none",    vibrate: [300, 100, 300],     diverted: false },
  UNKNOWN:         { color: "#5f6b66", icon: "?", pattern: "pat-none",    vibrate: [30, 60, 30], diverted: false },
  SPECIAL_DROPOFF: { color: "#c96500", icon: "⚡", pattern: "pat-zigzag",  vibrate: [60, 40, 60, 40, 60], diverted: true },
  DONATE_REUSE:    { color: "#7b3fa0", icon: "💜", pattern: "pat-cross",   vibrate: [120, 80, 120],      diverted: true },
};

export const QUICK_ITEMS = [
  "Greasy pizza box", "Iced coffee cup with lid & straw", "Chip bag", "Old phone charger",
  "Styrofoam takeout box", "Banana peel", "Amazon box", "Vape pen", "Broken drinking glass",
];

export const QUIZ_ITEMS = [
  { name: "Greasy pizza box", emoji: "🍕", bin: "BROWN_COMPOST", why: "Grease ruins paper recycling, but food-soiled paper is compostable." },
  { name: "Plastic water bottle", emoji: "🧴", bin: "BLUE_RECYCLING", why: "Rigid plastic bottles go blue. Cap can stay on." },
  { name: "Foam takeout container", emoji: "🥡", bin: "TRASH", why: "NYC doesn't recycle plastic foam." },
  { name: "Cereal box", emoji: "🥣", bin: "GREEN_PAPER", why: "Clean smooth cardboard goes green." },
  { name: "Banana peel", emoji: "🍌", bin: "BROWN_COMPOST", why: "All food scraps go in the brown bin." },
  { name: "Old laptop", emoji: "💻", bin: "SPECIAL_DROPOFF", why: "Electronics are illegal to trash in NYC." },
  { name: "Milk carton", emoji: "🥛", bin: "BLUE_RECYCLING", why: "Cartons go with metal, glass & plastic — not paper!" },
  { name: "Chip bag", emoji: "🥔", bin: "TRASH", why: "Shiny plastic film isn't recyclable curbside." },
  { name: "Used napkin", emoji: "🧻", bin: "BROWN_COMPOST", why: "Food-soiled paper composts." },
  { name: "Glass pasta sauce jar", emoji: "🫙", bin: "BLUE_RECYCLING", why: "Glass bottles and jars go blue. Rinse it." },
  { name: "Broken drinking glass", emoji: "🥃", bin: "TRASH", why: "Only glass bottles & jars are recyclable; wrap it safely." },
  { name: "Lithium-ion battery", emoji: "🔋", bin: "SPECIAL_DROPOFF", why: "Fire hazard — stores that sell them must take them back." },
  { name: "Wearable hoodie", emoji: "🧥", bin: "DONATE_REUSE", why: "Usable clothing should be donated." },
  { name: "Aluminum foil tray", emoji: "🍽️", bin: "BLUE_RECYCLING", why: "Foil wrap and trays are metal — blue bin." },
  { name: "Plastic shopping bag", emoji: "🛍️", bin: "TRASH", why: "DSNY puts soft plastic in the trash: bags jam the recycling machines." },
  { name: "Junk mail", emoji: "✉️", bin: "GREEN_PAPER", why: "Mail and envelopes (even window ones) go green." },
  { name: "Coffee grounds", emoji: "☕", bin: "BROWN_COMPOST", why: "Grounds and paper filters compost." },
  { name: "Toothpaste tube", emoji: "🪥", bin: "TRASH", why: "Squeeze tubes aren't accepted in NYC recycling." },
];

// Materials a rider can pick when BinWise isn't sure (or got it wrong). Values are rule categories.
export const MATERIAL_CHOICES = [
  ["paper", "Paper"], ["cardboard", "Cardboard"], ["paper_cup", "Paper cup"], ["rigid_plastic", "Hard plastic"],
  ["soft_plastic", "Plastic bag / film / wrapper"], ["foam", "Foam"], ["metal", "Metal"],
  ["glass_bottle_jar", "Glass bottle or jar"], ["glass_other", "Other glass / ceramic"], ["carton", "Carton"],
  ["food_scraps", "Food"], ["food_soiled_paper", "Greasy or food-soiled paper"], ["textiles", "Clothing / fabric"],
  ["electronics", "Electronics"], ["battery_rechargeable", "Rechargeable battery"], ["battery_alkaline", "AA/AAA battery"],
];
