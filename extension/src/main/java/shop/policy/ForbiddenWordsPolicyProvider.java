package shop.policy;

import java.util.function.Supplier;

import org.keycloak.models.RealmModel;
import org.keycloak.models.UserModel;
import org.keycloak.policy.PasswordPolicyConfigException;
import org.keycloak.policy.PasswordPolicyProvider;
import org.keycloak.policy.PolicyError;

/** Từ chối mật khẩu có chứa từ bị cấm. */
final class ForbiddenWordsPolicyProvider implements PasswordPolicyProvider {

    static final String ERROR = "invalidPasswordForbiddenWordMessage";

    private final Supplier<ForbiddenWords> configured;

    ForbiddenWordsPolicyProvider(Supplier<ForbiddenWords> configured) {
        this.configured = configured;
    }

    @Override
    public PolicyError validate(RealmModel realm, UserModel user, String password) {
        return validate(user.getUsername(), password);
    }

    @Override
    public PolicyError validate(String username, String password) {
        return configured.get().findIn(password)
                .map(word -> new PolicyError(ERROR, word))
                .orElse(null);
    }

    @Override
    public Object parseConfig(String value) {
        try {
            return ForbiddenWords.parse(value == null ? "" : value);
        } catch (IllegalArgumentException e) {
            throw new PasswordPolicyConfigException(e.getMessage());
        }
    }

    @Override
    public void close() {
        // Không giữ tài nguyên nào
    }
}
