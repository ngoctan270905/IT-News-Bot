IT_SOURCES = [
    {
        "name": "Hacker News",
        "type": "rss",
        "url": "https://hnrss.org/frontpage",
    },
    {
        "name": "Dev.to",
        "type": "rss",
        "url": "https://dev.to/feed",
    },
    {
        "name": "GitHub Trending",
        "type": "html",
        "url": "https://github.com/trending",
        "selector": "article.Box-row",
        "title_sel": "h2 a",
        "link_prefix": "https://github.com",
    },
    {
        "name": "InfoQ",
        "type": "rss",
        "url": "https://feed.infoq.com/",
    },
    {
        "name": "TechCrunch",
        "type": "rss",
        "url": "https://techcrunch.com/feed/",
    },
]
