export interface BlogPost {
  slug: string;
  author: string;
  body: string;
}

export const posts: BlogPost[] = [
  {
    slug: "spencer-barrett",
    author: "Spencer Barrett",
    body: `“Finding something good to eat shouldn't feel like a guessing game. Sometimes, when hunger hits, the hardest part is figuring out what you're actually in the mood for. Instead of endlessly scrolling through options or trying to remember every restaurant you've enjoyed, BiteSwipe makes discovering your next meal simple.
                Traditional search platforms are helpful, but they often focus more on what's nearby than what you're craving. You might know you want something delicious, but narrowing it down to a specific cuisine, dish, or restaurant can take more time than you'd like.
                That's where BiteSwipe comes in. By helping you discover food recommendations based on your personal preferences, BiteSwipe takes the guesswork out of deciding where and what to eat. Simply explore, swipe, and find your next favorite meal without the hassle.”`,
  },
  {
    slug: "vineet-gupta",
    author: "Vineet Gupta",
    body: `Deciding where to eat should be exciting, not stressful. We've all experienced spending way too much time scrolling through restaurant options, comparing menus, and trying to figure out what sounds good. BiteSwipe aims to make that decision easier by simplifying the process of finding your next meal.
                What makes BiteSwipe different is its ability to help users discover recommendations based on their personal preferences. Rather than relying on endless searches or generic restaurant suggestions, the app focuses on what you actually enjoy. Whether you're craving something specific or just looking for inspiration, BiteSwipe helps narrow down the options.
                Another great part of BiteSwipe is the opportunity to discover restaurants you might never have considered otherwise. By exploring different recommendations, users can find new favorites that match their mood, budget, and cravings. With just a few swipes, finding somewhere delicious to eat becomes quicker, easier, and more enjoyable.`,
  },
  {
    slug: "nick-garza",
    author: "Nick Garza",
    body: `"I'm someone who truly values quality time and meaningful connections with the people around me. Whether I'm catching up with old friends or spending time with family, I want to be fully present and enjoy every moment. BiteSwipe makes that easier by providing curated food recommendations that take the stress out of deciding where to eat.
                Instead of spending valuable time scrolling through endless reviews, comparing ratings, and debating restaurant options, BiteSwipe helps narrow down the choices. Its simple, swipe-based experience makes discovering new places fun, quick, and effortless. I can spend less time searching for the perfect spot and more time enjoying the company I'm with.
                At the end of the day, I believe some of the best conversations and memories happen around a table filled with great food. Finding the right place to eat shouldn't get in the way of those experiences. BiteSwipe helps bring people together by making food discovery easier, leaving more time for what really matters: good food, great company, and meaningful moments."`,
  },
  {
    slug: "mikai-miranda",
    author: "Mikai Miranda",
    body: `BiteSwipe gives users a simple and enjoyable way to take the stress out of deciding where to eat. Instead of endlessly searching for restaurants, users can swipe through nearby dining options in a familiar, Tinder-inspired experience. Discovering your next favorite restaurant becomes quick, interactive, and fun, making the decision process feel less like a chore and more like an experience of its own.
                With BiteSwipe, users can personalize their search by filtering restaurants based on the things that matter most to them. Whether it's distance, price range, or a specific type of cuisine, finding a place that fits your preferences has never been easier. These customizable options help narrow down the choices so you can spend less time searching and more time finding exactly what you're craving.
                Most food recommendation apps rely on long, overwhelming lists that leave users scrolling, comparing, and debating where to go. BiteSwipe offers a refreshing alternative by making restaurant discovery faster and more efficient. Whether you're looking for a place to enjoy a solo meal, planning a date, or trying to agree on a restaurant with a group of friends, BiteSwipe helps you find the perfect spot. Less debating, less scrolling, and more time enjoying great food!`,
  },
  {
    slug: "liam-horgan",
    author: "Liam Horgan",
    body: `"BiteSwipe is designed to make finding the perfect place to eat easier, faster, and more enjoyable. The app provides users with a convenient way to discover restaurants and explore dining options that fit their preferences. Each restaurant profile includes useful information such as its name, location, cuisine type, customer ratings, price range, photos, operating hours, phone number, and website. Everything users need to make an informed dining decision is available in one place.
                Whether you're exploring somewhere new or looking for a familiar favorite, BiteSwipe makes discovering nearby restaurants simple. Users can browse dining options in their area and explore different restaurants without having to jump between multiple apps or websites. By bringing essential restaurant information together in one place, BiteSwipe takes the guesswork out of choosing where to eat.
                What makes BiteSwipe even more useful is its ability to learn from users' preferences and past activity. By taking previous likes and orders into consideration, the app can provide more relevant recommendations over time. This creates a more personalized discovery experience, helping users find restaurants that match their tastes and introduce them to new places they might enjoy. The more users interact with BiteSwipe, the better equipped it becomes to help them discover their next great meal."`,
  },
];

export const initials = (name: string) =>
  name
    .split(" ")
    .map((part) => part[0])
    .join("");
