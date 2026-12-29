package shop.policy;

import org.keycloak.Config;
import org.keycloak.models.KeycloakSession;
import org.keycloak.models.KeycloakSessionFactory;
import org.keycloak.policy.PasswordPolicyProvider;
import org.keycloak.policy.PasswordPolicyProviderFactory;

/** Đăng ký quy tắc với Keycloak. Dùng trong realm: {@code forbiddenWords(shop,keycloak)}. */
public final class ForbiddenWordsPolicyProviderFactory implements PasswordPolicyProviderFactory {

    static final String ID = "forbiddenWords";

    @Override
    public String getId() {
        return ID;
    }

    @Override
    public PasswordPolicyProvider create(KeycloakSession session) {
        return new ForbiddenWordsPolicyProvider(
                () -> session.getContext().getRealm().getPasswordPolicy().getPolicyConfig(ID));
    }

    @Override
    public String getDisplayName() {
        return "Forbidden Words";
    }

    @Override
    public String getConfigType() {
        return PasswordPolicyProvider.STRING_CONFIG_TYPE;
    }

    @Override
    public String getDefaultConfigValue() {
        return "shop";
    }

    @Override
    public boolean isMultiplSupported() {
        return false;
    }

    @Override
    public void init(Config.Scope config) {
        // Không có cấu hình cấp máy chủ
    }

    @Override
    public void postInit(KeycloakSessionFactory factory) {
        // Không cần làm gì thêm
    }

    @Override
    public void close() {
        // Không giữ tài nguyên nào
    }
}
