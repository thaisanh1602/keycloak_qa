package shop.policy;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.lang.reflect.Proxy;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.keycloak.models.UserModel;
import org.keycloak.policy.PasswordPolicyConfigException;

class ForbiddenWordsPolicyProviderTest {

    private final ForbiddenWordsPolicyProvider provider =
            new ForbiddenWordsPolicyProvider(() -> ForbiddenWords.parse("shop"));

    private final UserModel lan = (UserModel) Proxy.newProxyInstance(
            getClass().getClassLoader(), new Class<?>[] {UserModel.class},
            (proxy, method, args) -> "getUsername".equals(method.getName()) ? "lan" : null);

    @Test
    void refusesForbiddenWordAndNamesIt() {
        var error = provider.validate("lan", "my-shop-2027");
        assertEquals("invalidPasswordForbiddenWordMessage", error.getMessage());
        assertArrayEquals(new Object[] {"shop"}, error.getParameters());
    }

    @Test
    void checksPasswordOfExistingUserToo() {
        assertEquals("invalidPasswordForbiddenWordMessage",
                provider.validate(null, lan, "my-shop-2027").getMessage());
        assertNull(provider.validate(null, lan, "mat-khau-tot"));
    }

    @Test
    void acceptsOtherPasswords() {
        assertNull(provider.validate("lan", "mat-khau-tot"));
    }

    @Test
    void parsesConfig() {
        assertInstanceOf(ForbiddenWords.class, provider.parseConfig("shop,keycloak"));
    }

    @ParameterizedTest
    @NullSource
    @ValueSource(strings = {"", "ab"})
    void reportsBadConfigToAdministrator(String config) {
        assertThrows(PasswordPolicyConfigException.class, () -> provider.parseConfig(config));
    }
}
