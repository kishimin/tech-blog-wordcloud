"""Invented article bodies in the HTML forms Qiita and Zenn return."""

# The forms were taken from both media's official syntax guides (docs/design.md 4.2);
# every sentence is invented. Each sample names the strings that must be gone and, in
# the same body, the sentences that must remain, so that returning nothing satisfies
# no sample.
#
# A frame carries no text on the media themselves. The samples put a fallback text
# into it, since only text can show whether the embed was left out.

# pyright: strict

from __future__ import annotations

from dataclasses import dataclass

from acceptance.article_media_stub import QIITA, ZENN


@dataclass(frozen=True)
class Sample:
    """One body with what the extracted text must and must not contain."""

    name: str
    source: str
    html: str
    kept: tuple[str, ...]
    removed: tuple[str, ...] = ()


# --- sentences that are analysed

PROSE = (
    Sample(
        name="qiita",
        source=QIITA,
        html=(
            '<h2 data-sourcepos="1:1-1:20"><span id="stew" class="fragment"></span>'
            '<a href="#stew"><i class="fa fa-link"></i></a>煮込みの下準備</h2>\n'
            '<p data-sourcepos="3:1-3:40">玉ねぎは弱火で炒める。'
            "<strong>焦がさない</strong>ことが大切で、"
            '<a href="https://example.com/knife">包丁の研ぎ方</a>も役に立つ。</p>\n'
            '<h3 data-sourcepos="5:1-5:20"><span id="list" class="fragment"></span>'
            '<a href="#list"><i class="fa fa-link"></i></a>買い物の一覧</h3>\n'
            '<ul data-sourcepos="7:1-8:20">\n'
            '<li data-sourcepos="7:1-7:20">新鮮な人参</li>\n'
            '<li data-sourcepos="8:1-8:20">乾燥した豆</li>\n</ul>\n'
            '<ol data-sourcepos="10:1-10:20">\n'
            '<li data-sourcepos="10:1-10:20">鍋を温める</li>\n</ol>\n'
            '<table data-sourcepos="12:1-14:20">\n<thead>\n<tr>\n'
            '<th>食材の名前</th>\n<th style="text-align: right">必要な分量</th>\n'
            "</tr>\n</thead>\n<tbody>\n<tr>\n"
            '<td>完熟トマト</td>\n<td style="text-align: right">三個ほど</td>\n'
            "</tr>\n</tbody>\n</table>\n"
            '<blockquote data-sourcepos="16:1-16:20">\n'
            '<p data-sourcepos="16:3-16:20">急がば弱火と祖母は言った。</p>\n'
            "</blockquote>\n"
        ),
        kept=(
            "煮込みの下準備",
            "玉ねぎは弱火で炒める。",
            "焦がさない",
            "包丁の研ぎ方",
            "買い物の一覧",
            "新鮮な人参",
            "乾燥した豆",
            "鍋を温める",
            "食材の名前",
            "必要な分量",
            "完熟トマト",
            "三個ほど",
            "急がば弱火と祖母は言った。",
        ),
    ),
    Sample(
        name="zenn",
        source=ZENN,
        html=(
            '<h2 id="soil" data-line="0" class="code-line">'
            '<a class="header-anchor-link" href="#soil" aria-hidden="true"></a>'
            " 土の作り方</h2>\n"
            '<p data-line="2" class="code-line">腐葉土を少しずつ混ぜる。'
            "<strong>踏み固めない</strong>ことが大切で、"
            '<a href="https://example.com/water" target="_blank">水やりの時間</a>'
            "も見直した。</p>\n"
            '<h3 id="tools" data-line="4" class="code-line">'
            '<a class="header-anchor-link" href="#tools" aria-hidden="true"></a>'
            " 道具の一覧</h3>\n"
            '<ul data-line="6" class="code-line">\n'
            '<li data-line="6" class="code-line">軽い移植ごて</li>\n'
            '<li data-line="7" class="code-line">丈夫な手袋</li>\n</ul>\n'
            '<ol data-line="9" class="code-line">\n'
            '<li data-line="9" class="code-line">畝を整える</li>\n</ol>\n'
            '<table data-line="11" class="code-line">\n<thead>\n<tr>\n'
            "<th>野菜の名前</th>\n<th>植える時期</th>\n"
            "</tr>\n</thead>\n<tbody>\n<tr>\n"
            "<td>丸いナス</td>\n<td>五月の連休</td>\n"
            "</tr>\n</tbody>\n</table>\n"
            '<blockquote data-line="15" class="code-line">\n'
            '<p data-line="15" class="code-line">庭は毎日少しずつ変わる。</p>\n'
            "</blockquote>\n"
        ),
        kept=(
            "土の作り方",
            "腐葉土を少しずつ混ぜる。",
            "踏み固めない",
            "水やりの時間",
            "道具の一覧",
            "軽い移植ごて",
            "丈夫な手袋",
            "畝を整える",
            "野菜の名前",
            "植える時期",
            "丸いナス",
            "五月の連休",
            "庭は毎日少しずつ変わる。",
        ),
    ),
)


# --- what is not a sentence

NOT_PROSE = (
    Sample(
        name="qiita-code-block",
        source=QIITA,
        html=(
            "<p>鍋の温度を測る。</p>\n"
            '<div class="code-frame" data-lang="js" data-sourcepos="3:1-5:3">'
            '<div class="code-lang"><span class="bold">thermometer.js</span></div>'
            '<div class="highlight"><pre><code><span class="kd">const</span> '
            '<span class="nx">boilingPoint</span> = 100; // 沸点の目安\n'
            "</code></pre></div></div>\n"
            "<p>測り終えたら火を止める。</p>\n"
        ),
        kept=("鍋の温度を測る。", "測り終えたら火を止める。"),
        removed=("thermometer", "const", "boilingPoint", "100", "沸点の目安"),
    ),
    Sample(
        name="zenn-code-block",
        source=ZENN,
        html=(
            '<p data-line="0" class="code-line">土の湿度を測る。</p>\n'
            '<div class="code-block-container">'
            '<div class="code-block-filename-container">'
            '<span class="code-block-filename">moisture.js</span></div>'
            '<pre class="shiki github-dark"><code class="code-line" data-line="2">'
            '<span class="line"><span style="color:#F97583">const</span>'
            "<span> dryLimit = 30; // 乾燥の目安</span></span>\n"
            "</code></pre></div>\n"
            '<p data-line="6" class="code-line">測り終えたら水をやる。</p>\n'
        ),
        kept=("土の湿度を測る。", "測り終えたら水をやる。"),
        removed=("moisture", "const", "dryLimit", "30", "乾燥の目安"),
    ),
    Sample(
        name="qiita-inline-code",
        source=QIITA,
        html="<p>火加減は<code>setFlame(弱)</code>で調整する。</p>\n",
        kept=("火加減は", "で調整する。"),
        removed=("setFlame", "弱"),
    ),
    Sample(
        name="zenn-inline-code",
        source=ZENN,
        html=(
            '<p data-line="0" class="code-line">散水の量は'
            "<code>setWater(多)</code>で調整する。</p>\n"
        ),
        kept=("散水の量は", "で調整する。"),
        removed=("setWater", "多"),
    ),
    Sample(
        name="qiita-url",
        source=QIITA,
        html=(
            '<p>献立は<a href="https://recipes.example.com/menu?week=3"'
            ' class="autolink" rel="nofollow noopener" target="_blank">'
            "https://recipes.example.com/menu?week=3</a>に置いた。</p>\n"
            '<p>詳しくは<a href="https://pantry.example.com/shelf">棚の整理術</a>'
            "が参考になる。</p>\n"
            "<p>保存の方法は http://storage.example.com/jar#lid を参照する。</p>\n"
            "<p>配達の予定はhttps://delivery.example.com/todayを確認する。</p>\n"
        ),
        kept=(
            "献立は",
            "に置いた。",
            "棚の整理術",
            "が参考になる。",
            "保存の方法は",
            "を参照する。",
            "配達の予定は",
            "を確認する。",
        ),
        removed=(
            "http",
            "example",
            "recipes",
            "menu",
            "week",
            "pantry",
            "shelf",
            "storage",
            "jar",
            "lid",
            "delivery",
            "today",
        ),
    ),
    Sample(
        name="zenn-url",
        source=ZENN,
        html=(
            '<p data-line="0" class="code-line">種の一覧は'
            '<a href="https://seeds.example.com/list?page=2" target="_blank"'
            ' rel="nofollow noopener noreferrer">'
            "https://seeds.example.com/list?page=2</a>に置いた。</p>\n"
            '<p data-line="2" class="code-line">詳しくは'
            '<a href="https://compost.example.com/bin" target="_blank">'
            "堆肥の作り方</a>が参考になる。</p>\n"
            '<p data-line="4" class="code-line">'
            "天気は http://weather.example.com/rain#week を参照する。</p>\n"
            '<p data-line="6" class="code-line">'
            "市場の予定はhttps://market.example.com/openを確認する。</p>\n"
        ),
        kept=(
            "種の一覧は",
            "に置いた。",
            "堆肥の作り方",
            "が参考になる。",
            "天気は",
            "を参照する。",
            "市場の予定は",
            "を確認する。",
        ),
        removed=(
            "http",
            "example",
            "seeds",
            "list",
            "page",
            "compost",
            "bin",
            "weather",
            "rain",
            "week",
            "market",
            "open",
        ),
    ),
    Sample(
        name="qiita-math",
        source=QIITA,
        html=(
            "<p>熱の伝わり方を式にする。</p>\n"
            '<div class="code-frame" data-lang="math" data-sourcepos="3:1-5:3">'
            '<div class="highlight"><pre><code>Q = \\lambda A\n'
            "</code></pre></div></div>\n"
            "<p>鍋の厚みは<span>$\\delta_{pan}$</span>と書く。</p>\n"
            "<p>火力を$W_{fire}$と置くと計算しやすい。</p>\n"
            "<p>合計は$$\\sum_{k} T_k$$となる。</p>\n"
        ),
        kept=(
            "熱の伝わり方を式にする。",
            "鍋の厚みは",
            "と書く。",
            "火力を",
            "と置くと計算しやすい。",
            "合計は",
            "となる。",
        ),
        removed=("$", "lambda", "delta", "pan", "W_", "fire", "sum", "T_k"),
    ),
    Sample(
        name="zenn-math",
        source=ZENN,
        html=(
            '<p data-line="0" class="code-line">日の当たり方を式にする。</p>\n'
            '<section class="zenn-katex code-line" data-line="2"><eqn>'
            '<embed-katex display-mode="1">L = \\omega S</embed-katex>'
            "</eqn></section>\n"
            '<p data-line="6" class="code-line">葉の角度は<embed-katex>'
            '<eq class="zenn-katex">\\theta_{leaf}</eq></embed-katex>と書く。</p>\n'
        ),
        kept=("日の当たり方を式にする。", "葉の角度は", "と書く。"),
        removed=("omega", "L =", "theta", "leaf"),
    ),
    Sample(
        name="qiita-image",
        source=QIITA,
        html=(
            "<p>完成した鍋を撮影した。</p>\n"
            '<p><a href="https://images.example.com/pot.png" target="_blank">'
            '<img src="https://images.example.com/pot.png" alt="湯気の立つ土鍋"'
            ' title="土鍋の写真" loading="lazy"></a></p>\n'
            '<figure><img src="https://images.example.com/cup.png" alt="青い湯のみ">'
            "<figcaption>食後のお茶も忘れない。</figcaption></figure>\n"
        ),
        kept=("完成した鍋を撮影した。", "食後のお茶も忘れない。"),
        removed=("湯気の立つ土鍋", "土鍋の写真", "青い湯のみ", "images", "png"),
    ),
    Sample(
        name="zenn-image",
        source=ZENN,
        html=(
            '<p data-line="0" class="code-line">咲いた花を撮影した。</p>\n'
            '<p data-line="2" class="code-line">'
            '<img src="https://images.example.com/rose.png" alt="雨上がりの薔薇"'
            ' class="md-img" loading="lazy"></p>\n'
            '<figure><img src="https://images.example.com/bee.png" alt="小さな蜂">'
            "<figcaption>虫の訪れも記録する。</figcaption></figure>\n"
        ),
        kept=("咲いた花を撮影した。", "虫の訪れも記録する。"),
        removed=("雨上がりの薔薇", "小さな蜂", "images", "png"),
    ),
    Sample(
        name="qiita-embedded-page",
        source=QIITA,
        html=(
            "<p>参考にした店を紹介する。</p>\n"
            '<iframe id="qiita-embed-content__1a2b"'
            ' src="https://qiita.com/embed-contents/link-card#qiita-embed__1a2b"'
            ' data-content="https%3A%2F%2Fshop.example.com" frameborder="0">'
            "表示できないカード</iframe>\n"
            "<p>週末にまた訪ねたい。</p>\n"
        ),
        kept=("参考にした店を紹介する。", "週末にまた訪ねたい。"),
        removed=("表示できないカード", "shop", "embed"),
    ),
    Sample(
        name="qiita-embedded-post",
        source=QIITA,
        html=(
            "<p>仲間の感想を載せる。</p>\n"
            '<blockquote class="twitter-tweet"><p lang="ja" dir="ltr">'
            "今夜はカレーにした</p>投稿者の山田"
            '<a href="https://twitter.com/example/status/1">四月一日の投稿</a>'
            "</blockquote>\n"
            "<script>loadWidgets();</script>\n"
            "<blockquote>\n<p>味見は三回までにする。</p>\n</blockquote>\n"
        ),
        # An ordinary quotation next to the embedded post is a sentence.
        kept=("仲間の感想を載せる。", "味見は三回までにする。"),
        removed=(
            "今夜はカレーにした",
            "投稿者の山田",
            "四月一日の投稿",
            "loadWidgets",
        ),
    ),
    Sample(
        name="zenn-embedded-page",
        source=ZENN,
        html=(
            '<p data-line="0" class="code-line">参考にした庭園を紹介する。</p>\n'
            '<span class="embed-block zenn-embedded zenn-embedded-card">'
            '<iframe id="zenn-embedded__3c4d"'
            ' src="https://embed.zenn.studio/card#zenn-embedded__3c4d"'
            ' data-content="https%3A%2F%2Fpark.example.com%2Ftour" frameborder="0">'
            "表示できないカード</iframe></span>"
            '<a href="https://park.example.com/tour" style="display:none"'
            ' target="_blank">https://park.example.com/tour</a>\n'
            '<p data-line="4" class="code-line">秋にまた訪ねたい。</p>\n'
        ),
        kept=("参考にした庭園を紹介する。", "秋にまた訪ねたい。"),
        removed=("表示できないカード", "http", "park", "tour", "embed"),
    ),
    Sample(
        name="zenn-embed-block",
        source=ZENN,
        html=(
            '<p data-line="0" class="code-line">植え付けの図を載せる。</p>\n'
            # The whole block is the embed, whatever it holds besides the frame.
            '<div class="embed-block zenn-embedded zenn-embedded-mermaid">'
            "<span>図の読み込み中</span>"
            '<iframe src="https://embed.zenn.studio/mermaid#5e6f"></iframe></div>\n'
            '<p data-line="4" class="code-line">図のとおりに苗を並べる。</p>\n'
        ),
        kept=("植え付けの図を載せる。", "図のとおりに苗を並べる。"),
        removed=("図の読み込み中", "mermaid"),
    ),
)


# --- dollar signs that are not formulas

DOLLARS = (
    Sample(
        name="qiita-prices",
        source=QIITA,
        html="<p>鍋は$100 と $200 の二種類があった。</p>\n",
        kept=("鍋は$100 と $200 の二種類があった。",),
    ),
    Sample(
        name="zenn-dollars",
        source=ZENN,
        html=(
            '<p data-line="0" class="code-line">'
            "看板には$特売$という飾り文字があった。</p>\n"
        ),
        kept=("看板には$特売$という飾り文字があった。",),
    ),
)


# --- neighbours without any white space between their tags

NEIGHBOURS = (
    Sample(
        name="qiita",
        source=QIITA,
        html=(
            '<h2 data-sourcepos="1:1-1:9"><span id="a" class="fragment"></span>'
            '<a href="#a"><i class="fa fa-link"></i></a>朝の支度</h2>'
            "<p>湯を沸かす</p><p>豆を挽く</p>"
            "<ul><li>白い皿</li><li>木の匙<ul><li>小さな匙</li></ul></li></ul>"
            "<table><thead><tr><th>曜日</th><th>主菜</th></tr></thead>"
            "<tbody><tr><td>月曜</td><td>焼き魚</td></tr>"
            "<tr><td>火曜</td><td>肉団子</td></tr></tbody></table>"
            "<blockquote><p>朝食は一日の要</p></blockquote><p>皿を洗う</p>"
        ),
        kept=(
            "朝の支度",
            "湯を沸かす",
            "豆を挽く",
            "白い皿",
            "木の匙",
            "小さな匙",
            "曜日",
            "主菜",
            "月曜",
            "焼き魚",
            "火曜",
            "肉団子",
            "朝食は一日の要",
            "皿を洗う",
        ),
    ),
    Sample(
        name="zenn",
        source=ZENN,
        html=(
            '<h2 id="b" data-line="0" class="code-line">'
            '<a class="header-anchor-link" href="#b" aria-hidden="true"></a>'
            " 夕方の手入れ</h2>"
            '<p data-line="1" class="code-line">雑草を抜く</p>'
            '<p data-line="2" class="code-line">支柱を立てる</p>'
            '<ul data-line="3" class="code-line"><li>赤い鉢</li>'
            "<li>長い紐<ul><li>細い紐</li></ul></li></ul>"
            "<table><thead><tr><th>区画</th><th>作物</th></tr></thead>"
            "<tbody><tr><td>東側</td><td>枝豆</td></tr>"
            "<tr><td>西側</td><td>胡瓜</td></tr></tbody></table>"
            "<blockquote><p>土は嘘をつかない</p></blockquote><p>門を閉める</p>"
        ),
        kept=(
            "夕方の手入れ",
            "雑草を抜く",
            "支柱を立てる",
            "赤い鉢",
            "長い紐",
            "細い紐",
            "区画",
            "作物",
            "東側",
            "枝豆",
            "西側",
            "胡瓜",
            "土は嘘をつかない",
            "門を閉める",
        ),
    ),
)
