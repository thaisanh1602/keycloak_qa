package shop.policy;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.util.Optional;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class ForbiddenWordsTest {

    private final ForbiddenWords words = ForbiddenWords.parse("shop, Điện Máy");

    @ParameterizedTest
    @ValueSource(strings = {"shop", "my-shop-2027", "2027shop", "SHOP2027", "$h0p2027", "5hop2027"})
    void findsWordAnywhereAndDisguised(String password) {
        assertEquals(Optional.of("shop"), words.findIn(password));
    }

    @ParameterizedTest
    @ValueSource(strings = {"điện máy 1", "dien may 1", "ĐIỆN MÁY 1", "D13N M4Y", "d1en m@y"})
    void ignoresAccentsAndReportsWordAsConfigured(String password) {
        assertEquals(Optional.of("Điện Máy"), words.findIn(password));
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "sho", "s-h-o-p", "khong lien quan"})
    void acceptsOtherPasswords(String password) {
        assertEquals(Optional.empty(), words.findIn(password));
    }

    @Test
    void reportsFirstWordInConfigOrder() {
        assertEquals(Optional.of("shop"), words.findIn("dien may shop"));
    }

    @Test
    void ignoresEmptyItemsInConfig() {
        assertEquals(Optional.of("abc"), ForbiddenWords.parse(" , abc ,,").findIn("xabcx"));
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "  ", ",", " , "})
    void refusesEmptyConfig(String config) {
        assertThrows(IllegalArgumentException.class, () -> ForbiddenWords.parse(config));
    }

    @Test
    void refusesWordsThatWouldBlockAlmostEverything() {
        var error = assertThrows(IllegalArgumentException.class,
                () -> ForbiddenWords.parse("shop,ab"));
        assertEquals("Forbidden word 'ab' is shorter than 3", error.getMessage());
    }
}
