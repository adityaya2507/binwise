// Search regression suite for the offline guide: real phrasings, misspellings, synonyms, questions.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { searchItems, editDistance } from "../frontend/js/guide-search.js";

const guide = JSON.parse(readFileSync(new URL("../frontend/data/guide.json", import.meta.url)));
const items = guide.items;
const binOf = (item) => guide.rules[item.rule].bin;

// [query, expected first result's name (substring), expected bin]
const CASES = [
  ["pizza box", "Pizza box", null],
  ["greasy pizza box", "Pizza box (greasy)", "BROWN_COMPOST"],
  ["can i recycle a greasy pizza box?", "Pizza box (greasy)", "BROWN_COMPOST"],
  ["coffee cup", "coffee cup", null],
  ["paper coffee cup", "Paper coffee cup", "GREEN_PAPER"],
  ["iced coffee cup", "Iced coffee cup", "BLUE_RECYCLING"],
  ["styrofoam", "Foam", "TRASH"],
  ["batteries", "batter", null],
  ["AA batteries", "AA and AAA", "TRASH"],
  ["lithium battery", "Lithium-ion battery", "SPECIAL_DROPOFF"],
  ["where do old laptops go", "Laptop", "SPECIAL_DROPOFF"],
  ["what do i do with an old phone", "Phone", "SPECIAL_DROPOFF"],
  ["plastic bag", "Plastic shopping bag", "TRASH"],
  ["grocery bag", "shopping bag", "TRASH"],
  ["milk carton", "Milk carton", "BLUE_RECYCLING"],
  ["juice box", "Juice box", "BLUE_RECYCLING"],
  ["tin foil", "Aluminum foil", "BLUE_RECYCLING"],
  ["aluminium foil", "Aluminum foil", "BLUE_RECYCLING"],
  ["bananna peel", "Fruit and vegetable scraps", "BROWN_COMPOST"],
  ["egg shells", "Eggs and eggshells", "BROWN_COMPOST"],
  ["chicken bones", "Meat and bones", "BROWN_COMPOST"],
  ["napkins", "Used napkin", "BROWN_COMPOST"],
  ["tea bag", "Tea bag", "BROWN_COMPOST"],
  ["toothpaste", "Toothpaste tube", "TRASH"],
  ["chip bag", "Chip bag", "TRASH"],
  ["candy wrapper", "Candy wrapper", "TRASH"],
  ["mirror", "Mirror", "TRASH"],
  ["wine glass", "Drinking glass", "TRASH"],
  ["wine bottle", "Glass bottle", "BLUE_RECYCLING"],
  ["pasta sauce jar", "Glass jar", "BLUE_RECYCLING"],
  ["shampoo", "Shampoo bottle", "BLUE_RECYCLING"],
  ["yogurt", "Yogurt cup", "BLUE_RECYCLING"],
  ["tupperware", "Plastic food storage container", "BLUE_RECYCLING"],
  ["plastic fork", "Plastic cutlery", "BLUE_RECYCLING"],
  ["amazon box", "Shipping box", "GREEN_PAPER"],
  ["cardbord box", "box", "GREEN_PAPER"],
  ["newspaper", "Newspaper", "GREEN_PAPER"],
  ["mattress", "Mattress", "TRASH"],
  ["couch", "Sofa or couch", "TRASH"],
  ["fridge", "Refrigerator", "SPECIAL_DROPOFF"],
  ["air conditioner", "Air conditioner", "SPECIAL_DROPOFF"],
  ["microwave", "Microwave", "BLUE_RECYCLING"],
  ["paint", "paint", null],
  ["motor oil", "Motor oil", "SPECIAL_DROPOFF"],
  ["needles", "Needles and syringes", "SPECIAL_DROPOFF"],
  ["expired medicine", "Medications", "SPECIAL_DROPOFF"],
  ["old clothes", "Clothes", "DONATE_REUSE"],
  ["sneakers", "Shoes", "DONATE_REUSE"],
  ["diapers", "Diaper", "TRASH"],
  ["vape", "Vape", "SPECIAL_DROPOFF"],
  ["k cup", "Coffee pod", "BLUE_RECYCLING"],
  ["christmas lights", "String lights", "TRASH"],
  ["christmas tree", "Christmas tree", "BROWN_COMPOST"],
  ["ice cream", "Ice cream tub", "TRASH"],
  ["bubble wrap", "Bubble wrap", "TRASH"],
  ["packing peanuts", "Packing peanuts", "TRASH"],
  ["propane", "Propane tank", "SPECIAL_DROPOFF"],
  ["lightbulb", "Light bulb", "TRASH"],
  ["cfl", "Fluorescent or CFL bulb", "SPECIAL_DROPOFF"],
  ["coffee grounds", "Coffee grounds", "BROWN_COMPOST"],
  ["hanger", "hanger", null],
  ["pots and pans", "Pots and pans", "BLUE_RECYCLING"],
  ["lightre", "Lighter", "SPECIAL_DROPOFF"],
  ["ketchup packet", "Condiment packet", "TRASH"],
  // brand and product names
  ["coke can", "Aluminum can", "BLUE_RECYCLING"],
  ["poland spring bottle", "Plastic water bottle", "BLUE_RECYCLING"],
  ["starbucks cup", "coffee cup", null],
  ["amazon box", "Shipping box", "GREEN_PAPER"],
  ["doritos", "Chip bag", "TRASH"],
  ["capri sun", "Drink pouch", "TRASH"],
  ["iphone", "Phone", "SPECIAL_DROPOFF"],
  ["airpods", "Headphones", "SPECIAL_DROPOFF"],
  ["pampers", "Diaper", "TRASH"],
  ["ben and jerrys", "Ice cream tub", "TRASH"],
  ["tupperware", "Plastic food storage", "BLUE_RECYCLING"],
  ["oatly", "Plant milk carton", "BLUE_RECYCLING"],
  ["saran wrap", "Plastic film", "TRASH"],
  ["playstation", "Game console", "SPECIAL_DROPOFF"],
];

test("the guide has hundreds of distinct items, each tied to a verified rule", () => {
  assert.ok(items.length >= 250, `${items.length} items`);
  const names = new Set(items.map((i) => i.name.toLowerCase()));
  assert.equal(names.size, items.length, "duplicate names");
  for (const item of items) assert.ok(guide.rules[item.rule], item.name);
  for (const rule of Object.values(guide.rules)) assert.match(rule.source_url, /^https:\/\//);
});

for (const [query, expected, bin] of CASES) {
  test(`search: "${query}"`, () => {
    const results = searchItems(items, query);
    assert.ok(results.length, `no results for "${query}"`);
    assert.ok(results[0].name.toLowerCase().includes(expected.toLowerCase()),
      `"${query}" → first result "${results[0].name}", expected "${expected}"`);
    if (bin) assert.equal(binOf(results[0]), bin);
  });
}

test("every item has a material group for the filter", () => {
  const groups = new Set(["metal", "glass", "plastic", "paper", "food", "electronics", "hazardous", "textiles", "bulky", "other"]);
  for (const item of items) assert.ok(groups.has(item.group), `${item.name}: ${item.group}`);
});

test("nonsense finds nothing rather than something random", () => {
  assert.equal(searchItems(items, "qwxzv").length, 0);
});

test("edit distance counts swaps as one typo", () => {
  assert.equal(editDistance("lihgt", "light"), 1);
  assert.equal(editDistance("box", "fox"), 1);
});
