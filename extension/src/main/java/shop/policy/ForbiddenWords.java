package shop.policy;

import java.text.Normalizer;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Optional;

/** Danh sách từ không được có trong mật khẩu, ví dụ tên công ty. */
final class ForbiddenWords {

    /** Từ quá ngắn sẽ cấm nhầm hầu hết mật khẩu. */
    static final int MIN_LENGTH = 3;

    private final List<String> words;

    private ForbiddenWords(List<String> words) {
        this.words = words;
    }

    /** Đọc danh sách cách nhau bằng dấu phẩy. */
    static ForbiddenWords parse(String config) {
        List<String> words = Arrays.stream(config.split(","))
                .map(String::strip)
                .filter(word -> !word.isEmpty())
                .toList();
        if (words.isEmpty()) {
            throw new IllegalArgumentException("At least one forbidden word is required");
        }
        for (String word : words) {
            if (word.length() < MIN_LENGTH) {
                throw new IllegalArgumentException(
                        "Forbidden word '" + word + "' is shorter than " + MIN_LENGTH);
            }
        }
        return new ForbiddenWords(words);
    }

    /** Từ bị cấm đầu tiên có trong mật khẩu, viết như trong cấu hình. */
    Optional<String> findIn(String password) {
        String simplified = simplify(password);
        return words.stream().filter(word -> simplified.contains(simplify(word))).findFirst();
    }

    /** Bỏ dấu, chữ hoa và các cách thay ký tự quen thuộc: "$H0P" thành "shop". */
    private static String simplify(String text) {
        String plain = Normalizer.normalize(text, Normalizer.Form.NFD)
                .replaceAll("\\p{M}", "")
                .toLowerCase(Locale.ROOT);
        StringBuilder result = new StringBuilder();
        for (char c : plain.toCharArray()) {
            result.append(switch (c) {
                case 'đ' -> 'd';
                case '0' -> 'o';
                case '1' -> 'i';
                case '3' -> 'e';
                case '4', '@' -> 'a';
                case '5', '$' -> 's';
                default -> c;
            });
        }
        return result.toString();
    }
}
