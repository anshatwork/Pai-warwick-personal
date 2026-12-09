// The dataset has category names ("whole milk", "rolls/buns"), not products,
// so each item gets an emoji. Rules are checked in order; the first keyword
// found in the name wins, so specific words come before general ones.
const RULES: [string, string][] = [
  ["shopping bags", "🛍️"], ["bags", "🛍️"], ["cling film", "🧻"],
  ["cat food", "🐈"], ["dog food", "🐕"], ["pet care", "🐾"],
  ["ice cream", "🍨"], ["frozen dessert", "🍨"], ["dessert", "🍮"], ["pudding", "🍮"],
  ["frozen fish", "🐟"], ["canned fish", "🐟"], ["fish", "🐟"],
  ["frozen chicken", "🍗"], ["chicken", "🍗"], ["turkey", "🦃"],
  ["frozen potato", "🍟"], ["potato", "🥔"], ["frozen fruits", "🍓"], ["frozen meals", "🍱"],
  ["frozen vegetables", "🥦"], ["pickled", "🥒"], ["canned vegetables", "🥫"], ["canned fruit", "🥫"],
  ["root vegetables", "🥕"], ["specialty vegetables", "🫑"], ["vegetable juice", "🧃"], ["vegetables", "🥬"],
  ["tropical fruit", "🍍"], ["citrus", "🍊"], ["pip fruit", "🍎"], ["berries", "🫐"], ["grapes", "🍇"], ["fruit", "🍑"],
  ["onion", "🧅"], ["herbs", "🌿"], ["spices", "🌶️"], ["salt", "🧂"], ["sugar", "🍬"], ["sweetener", "🍬"],
  ["butter milk", "🥛"], ["condensed milk", "🥛"], ["uht-milk", "🥛"], ["milk", "🥛"],
  ["cream cheese", "🧀"], ["cheese", "🧀"], ["curd", "🥣"], ["yogurt", "🥣"],
  ["whipped", "🍦"], ["cream", "🍦"], ["butter", "🧈"], ["margarine", "🧈"], ["fat", "🧈"], ["oil", "🫒"],
  ["eggs", "🥚"], ["frankfurter", "🌭"], ["sausage", "🌭"], ["ham", "🍖"], ["liver loaf", "🍖"],
  ["hamburger", "🍔"], ["beef", "🥩"], ["pork", "🥓"], ["meat", "🥩"],
  ["brown bread", "🍞"], ["white bread", "🍞"], ["semi-finished bread", "🥖"], ["zwieback", "🍞"], ["bread", "🍞"],
  ["rolls", "🥯"], ["pastry", "🥐"], ["bakery", "🥐"], ["waffles", "🧇"], ["cake", "🍰"], ["flour", "🌾"],
  ["baking powder", "🧁"], ["cereals", "🥣"], ["rice", "🍚"], ["pasta", "🍝"], ["soups", "🍲"],
  ["instant coffee", "☕"], ["coffee", "☕"], ["tea", "🍵"], ["cocoa", "🍫"], ["chocolate", "🍫"],
  ["candy", "🍭"], ["chewing gum", "🍬"], ["specialty bar", "🍫"], ["popcorn", "🍿"], ["salty snack", "🥨"],
  ["nut", "🥜"], ["snack", "🥨"], ["honey", "🍯"], ["jam", "🍓"], ["sweet spreads", "🍯"], ["syrup", "🍯"],
  ["ketchup", "🍅"], ["mustard", "🌭"], ["mayonnaise", "🥚"], ["sauce", "🥫"], ["dressing", "🥗"], ["vinegar", "🫙"],
  ["bottled water", "💧"], ["soda", "🥤"], ["juice", "🧃"],
  ["canned beer", "🍺"], ["bottled beer", "🍺"], ["prosecco", "🥂"], ["sparkling wine", "🥂"], ["wine", "🍷"],
  ["whisky", "🥃"], ["brandy", "🥃"], ["rum", "🥃"], ["liqu", "🥃"], ["beverages", "🧃"],
  ["napkins", "🧻"], ["kitchen towels", "🧻"], ["toilet", "🧻"], ["soap", "🧼"], ["detergent", "🧴"],
  ["softener", "🧴"], ["cleaner", "🧽"], ["decalcifier", "🧽"], ["dental", "🪥"], ["hair", "💇"],
  ["skin care", "🧴"], ["cosmetics", "💄"], ["make up", "💄"], ["hygiene", "🧴"], ["sanitary", "🧴"],
  ["candles", "🕯️"], ["light bulbs", "💡"], ["newspapers", "📰"], ["photo", "📷"], ["flower", "🌷"],
  ["pot plants", "🪴"], ["cookware", "🍳"], ["kitchen utensil", "🥄"], ["dishes", "🍽️"],
];

const cache = new Map<string, string>();

export function itemIcon(item: string): string {
  const name = item.toLowerCase();
  let icon = cache.get(name);
  if (icon === undefined) {
    icon = RULES.find(([word]) => name.includes(word))?.[1] ?? "🛒";
    cache.set(name, icon);
  }
  return icon;
}
