import Foundation

var failures = 0
var checks = 0

func check(_ condition: Bool, _ label: String) {
    checks += 1
    if !condition {
        failures += 1
        print("FAIL  \(label)")
    }
}

func checkEqual<T: Equatable>(_ a: T, _ b: T, _ label: String) {
    checks += 1
    if a != b {
        failures += 1
        print("FAIL  \(label)\n      got: \(a)\n      want: \(b)")
    }
}

// MARK: - sentence splitting

let long = "我今天下午想去火车站接一个朋友，然后我们一起吃饭。明天早上八点出发！"
let parts = TextUtils.splitSentences(long)
check(parts.count == 2, "long sentence splits on 。 and ！ (got \(parts.count))")
check(parts.allSatisfy { $0.count <= 60 }, "every chunk fits 60 chars")
check(parts[0].hasSuffix("。"), "chunk keeps its terminator")

let noStop = TextUtils.splitSentences("你好")
checkEqual(noStop, ["你好"], "single short phrase is one chunk")

let english = TextUtils.splitSentences("Hello there. How are you?")
check(english.count == 2, "english punctuation splits (got \(english.count))")

let veryLong = String(repeating: "这是一句很长的话，", count: 12)
let capped = TextUtils.splitSentences(veryLong)
check(capped.allSatisfy { $0.count <= 60 }, "over-long text capped at 60")
check(capped.count > 1, "over-long text becomes multiple chunks")

// MARK: - language detection

check(TextUtils.looksLikeEnglish("Could you show me the way to the station?"), "english sentence detected")
check(!TextUtils.looksLikeEnglish("火车站在哪里"), "chinese not detected as english")
check(!TextUtils.looksLikeEnglish("OK"), "single token is not enough to be english")
check(!TextUtils.looksLikeEnglish("你好 hello"), "mixed with CJK is chinese")
check(TextUtils.looksLikeEnglish("Where is it"), "two latin words is english")

// MARK: - normalisation

checkEqual(TextUtils.normalize("Hello, world!"), TextUtils.normalize("Hello world"), "punctuation ignored")
check(TextUtils.normalize("你好") != TextUtils.normalize("再见"), "different text differs")
checkEqual(TextUtils.normalize("你好。"), TextUtils.normalize("你好?"), "only punctuation differs")
checkEqual(TextUtils.splitSentences("It costs 3.5 dollars").count, 1, "decimal point is not a sentence end")

// MARK: - corpus persistence

let dir = FileManager.default.temporaryDirectory.appendingPathComponent("corpus-test-\(UUID().uuidString)")
try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)

let store = CorpusStore(directory: dir)
store.add(source: "火车站在哪里？", translation: "Where is the train station?", direction: "zh>en")
store.add(source: "Could you help me?", translation: "你能帮我吗？", direction: "en>zh")
checkEqual(store.records.count, 2, "two records stored")

// reopen: this is the regression that lost the corpus on every restart
let reopened = CorpusStore(directory: dir)
checkEqual(reopened.records.count, 2, "records survive a restart")
checkEqual(reopened.records[0].translation, "Where is the train station?", "translation persisted")
checkEqual(reopened.records[1].direction, "en>zh", "direction persisted")
check(reopened.records[0].spokeChinese, "zh>en marked as spoken chinese")

let groups = reopened.groupedByDay()
checkEqual(groups.count, 1, "one day group")
checkEqual(groups[0].items.count, 2, "both items in the group")

reopened.delete(reopened.records[0])
let afterDelete = CorpusStore(directory: dir)
checkEqual(afterDelete.records.count, 1, "delete persists")

afterDelete.clear()
let afterClear = CorpusStore(directory: dir)
checkEqual(afterClear.records.count, 0, "clear persists")

try? FileManager.default.removeItem(at: dir)


// MARK: - pronunciation scoring

let perfect = Pronunciation.score(target: "Take me to the train station",
                                  heard: "take me to the train station")
checkEqual(perfect.score, 100, "identical sentence scores 100")
checkEqual(perfect.correctCount, 6, "all six words correct")
checkEqual(perfect.missingCount, 0, "nothing missing")

let dropped = Pronunciation.score(target: "Take me to the train station",
                                  heard: "take me to train station")
check(dropped.score < 100, "dropping a word lowers the score (got \(dropped.score))")
checkEqual(dropped.missingCount, 1, "one word missing")
checkEqual(dropped.words.filter { $0.status == .missing }.first?.target, "the", "the missing word is 'the'")

let nearMiss = Pronunciation.score(target: "I want to go to the station",
                                   heard: "I want to go to the stations")
checkEqual(nearMiss.closeCount, 1, "plural slip counts as close")
check(nearMiss.score >= 90 && nearMiss.score < 100, "near miss scores high but not 100 (got \(nearMiss.score))")

let extra = Pronunciation.score(target: "Where is the station", heard: "where is the train station")
checkEqual(extra.extras, ["train"], "extra word reported, not penalised")
checkEqual(extra.correctCount, 4, "still four correct words")

let silent = Pronunciation.score(target: "Good morning", heard: "")
checkEqual(silent.score, 0, "nothing heard scores zero")
checkEqual(silent.missingCount, 2, "all words missing when silent")

let nonsense = Pronunciation.score(target: "Good morning", heard: "banana umbrella")
check(nonsense.score == 0, "unrelated speech scores zero (got \(nonsense.score))")

checkEqual(Pronunciation.tokenize("Hello, world! 42"), ["hello", "world", "42"], "tokenizer strips punctuation and keeps numbers")
checkEqual(Pronunciation.editDistance("station", "stations"), 1, "edit distance of one")
checkEqual(Pronunciation.editDistance("", "abc"), 3, "edit distance to empty")


// MARK: - practice defaults
check(PracticeDefaults.sentences.count >= 5, "there is always something to practise")
check(PracticeDefaults.sentences.allSatisfy { !TextUtils.looksLikeEnglish($0) == false },
      "default practice sentences are english")
check(Set(PracticeDefaults.sentences).count == PracticeDefaults.sentences.count,
      "default sentences are unique")


// MARK: - practice cycling
let first = PracticeDefaults.sentences[0]
let second = PracticeDefaults.next(after: first)
check(second != first, "换一句 changes the sentence")
checkEqual(second, PracticeDefaults.sentences[1], "cycles to the next one")
checkEqual(PracticeDefaults.next(after: PracticeDefaults.sentences.last!),
           first, "wraps around at the end")
checkEqual(PracticeDefaults.next(after: "a sentence from the corpus"),
           first, "unknown input restarts at the beginning")
var seen = Set<String>()
var cursor = first
for _ in 0..<PracticeDefaults.sentences.count {
    seen.insert(cursor)
    cursor = PracticeDefaults.next(after: cursor)
}
checkEqual(seen.count, PracticeDefaults.sentences.count, "cycling visits every sentence")
checkEqual(cursor, first, "a full cycle returns to the start")


// MARK: - display pagination (glasses are 3 lines x 16 cells)
let shortLine = "Where is the train station?"
checkEqual(TextUtils.paginate(shortLine).count, 1, "a sentence that fits stays one page")
checkEqual(TextUtils.cellWidth("abc"), 3, "ascii counts one cell each")
checkEqual(TextUtils.cellWidth("中文"), 4, "cjk counts two cells each")

let longEn = "I would like to book a table for two people at seven o'clock this evening please"
let pages = TextUtils.paginate(longEn)
check(pages.count > 1, "a long sentence becomes several pages (got \(pages.count))")
check(pages.allSatisfy { TextUtils.cellWidth($0) <= 48 }, "every page fits 3x16 cells")
check(pages.joined(separator: " ").replacingOccurrences(of: "  ", with: " ")
        .split(separator: " ").joined(separator: " ")
      == longEn.split(separator: " ").joined(separator: " "),
      "pages preserve every word")

let longZh = String(repeating: "这是一个很长的中文句子，", count: 6)
let zhPages = TextUtils.paginate(longZh)
check(zhPages.count > 1, "long chinese paginates too")
check(zhPages.allSatisfy { TextUtils.cellWidth($0) <= 48 }, "chinese pages fit the display")
checkEqual(TextUtils.paginate("").count, 0, "empty text has no pages")


// MARK: - translation sanity
check(TextUtils.isTranslated("Where is the station?", from: "火车站在哪里？", target: "en"),
      "real chinese->english counts as translated")
check(!TextUtils.isTranslated("火车站在哪里？", from: "火车站在哪里？", target: "en"),
      "echoed chinese is not a translation")
check(!TextUtils.isTranslated("好的", from: "好的", target: "en"),
      "echoed short chinese rejected")
check(TextUtils.isTranslated("你能帮我吗？", from: "Could you help me?", target: "zh"),
      "english->chinese counts")
check(!TextUtils.isTranslated("Could you help me?", from: "Could you help me?", target: "zh"),
      "echoed english rejected for zh target")
check(!TextUtils.isTranslated("", from: "你好", target: "en"), "empty output rejected")

// paging timing grows with content
let shortPageSeconds = TextUtils.pageSeconds(for: "Where is it?")
let longPageSeconds = TextUtils.pageSeconds(for: "I would like to book a table for two at seven please")
check(longPageSeconds > shortPageSeconds, "longer pages stay on screen longer")
check(shortPageSeconds >= 2.8, "short pages are not flashed (\(shortPageSeconds)s)")
check(longPageSeconds <= 6.5, "long pages do not drag (\(longPageSeconds)s)")


// MARK: - pages must fit the glasses after word wrapping
// The firmware wraps by cell width and keeps only the last 3 lines, so a page
// that wraps to 4 lines loses its beginning: that was the "only the second
// half shows up" bug.
func wrappedLineCount(_ text: String, cells: Int = 16) -> Int {
    var lines = 1
    var width = 0
    for word in text.split(separator: " ") {
        let w = TextUtils.cellWidth(String(word))
        if width == 0 {
            width = w
        } else if width + 1 + w <= cells {
            width += 1 + w
        } else {
            lines += 1
            width = w
        }
        while width > cells {          // a single word longer than the line
            lines += 1
            width -= cells
        }
    }
    return lines
}

let sample = "I would like to book a table for two people at seven o'clock this evening please thanks"
for (index, page) in TextUtils.paginate(sample, cellsPerLine: 16, lines: 2).enumerated() {
    let lines = wrappedLineCount(page)
    check(lines <= 3, "page \(index) wraps to \(lines) lines, must be <= 3")
}

var worst = 0
for word in ["supercalifragilisticexpialidocious", "a"] {
    let page = String(repeating: word + " ", count: 8)
    worst = max(worst, wrappedLineCount(page))
}

let longChunk = String(repeating: "这是很长的一句话，", count: 5)
for chunk in TextUtils.splitSentences(longChunk, maxLength: 40) {
    check(TextUtils.cellWidth(chunk) <= 40, "chunk within 40 cells")
}

print("\n\(checks) checks, \(failures) failures")
exit(failures == 0 ? 0 : 1)
