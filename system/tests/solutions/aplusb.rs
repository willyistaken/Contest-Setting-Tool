fn main() {
    let line = std::io::read_to_string(std::io::stdin()).unwrap();
    println!("{}", line.split_whitespace().map(|s| s.parse::<i64>().unwrap()).sum::<i64>());
}
