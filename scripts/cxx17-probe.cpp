// ABI probe only; run after checking its loader and symbol requirements.
#include <iostream>
#include <optional>
#include <string_view>
int main() {
    std::optional<std::string_view> message{"HisiELEC C++17 ABI probe"};
    std::cout << *message << '\n';
}
